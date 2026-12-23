"""Validate the complete v1 snapshot before writing any catalogue rows."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.dialects.postgresql import insert

from app.db import engine
from app.schemas import City

SOURCE = Path(__file__).resolve().parents[2] / "1797832421911-twiggy_genie_v1/twiggy_genie_v1"


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_min_length=1)
    name: str = Field(max_length=256)
    rating: float = Field(ge=0, le=5, multiple_of=0.1)


class Venue(Record):
    id: str = Field(pattern=r"^R[0-9]{3}$")
    city: City
    cuisine: str = Field(max_length=256)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    is_open: bool
    open_hours: str
    description: str
    price_band: int = Field(ge=1, le=4)


class Dish(Record):
    id: str = Field(pattern=r"^D[0-9]{4}$")
    restaurant_id: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]]
    price: int = Field(ge=0, le=10_000_000)
    prep_minutes: int = Field(ge=0, le=1440)


def load(folder):
    digest = hashlib.sha256()
    errors = []

    def records(name, model, expected):
        raw = (folder / (name + ".json")).read_bytes()
        digest.update(name.encode() + b"\0" + raw)
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise ValueError(f"{name} must be an array")
        valid = []
        for index, row in enumerate(rows):
            try:
                record = model.model_validate(row)
                if record.id not in expected:
                    raise ValueError("duplicate or unexpected ID")
                expected.remove(record.id)
                valid.append(record)
            except ValidationError as exc:
                errors.append([name, index, [e["loc"] for e in exc.errors()]])
            except ValueError as exc:
                errors.append([name, index, str(exc)])
        if expected:
            errors.append([name, "missing IDs", sorted(expected)])
        return valid

    venues = records("restaurants", Venue, {f"R{i:03}" for i in range(1, 121)})
    dishes = records("dishes", Dish, {f"D{i:04}" for i in range(1, 3001)})
    if sorted(Counter(v.city for v in venues).values()) != [20] * 6:
        errors.append("Expected 20 restaurants in each city")
    if Counter(d.restaurant_id for d in dishes) != {v.id: 25 for v in venues}:
        errors.append("Expected 25 dishes per known restaurant")
    if errors:
        raise ValueError(json.dumps({"rejections": errors}))
    return venues, dishes, digest.hexdigest()


def upsert(db, table, rows):
    stmt = insert(table)
    updates = {key: stmt.excluded[key] for key in rows[0] if key != "source_id"}
    db.execute(stmt.on_conflict_do_update(
        index_elements=["source_id"], set_={**updates, "updated_at": func.now()}
    ), rows)


def save(db, venues, dishes, digest):
    meta = MetaData()
    batches, restaurants, items = [
        Table(name, meta, autoload_with=db) for name in ("import_batches", "restaurants", "dishes")
    ]
    existing = db.scalar(select(batches.c.id).where(
        batches.c.source_name == "twiggy_genie",
        batches.c.source_sha256 == digest,
        batches.c.status == "COMPLETED",
    ).limit(1))
    if existing is not None:
        return None
    batch = db.scalar(batches.insert().values(
        source_name="twiggy_genie", source_version="v1", source_sha256=digest,
        importer_version=1, mapping_version=1, status="IMPORTING",
        restaurants_seen=len(venues), dishes_seen=len(dishes), rejected_rows=0,
        validation_report={"cities": 6, "dishes_per_restaurant": 25},
    ).returning(batches.c.id))
    upsert(db, restaurants, [
        dict(source_id=v.id, name=v.name, city=v.city, cuisines=[v.cuisine],
             latitude=v.lat, longitude=v.lng, rating=v.rating, is_open=v.is_open,
             price_band=v.price_band, opening_hours=v.open_hours, description=v.description,
             import_batch_id=batch, source_payload=v.model_dump()) for v in venues
    ])
    ids = dict(db.execute(select(restaurants.c.source_id, restaurants.c.id)).all())
    upsert(db, items, [
        dict(source_id=d.id, restaurant_id=ids[d.restaurant_id], name=d.name,
             price_paise=d.price * 100, veg_type=d.veg_type, rating=d.rating,
             is_jain_friendly=d.jain_friendly, spice_level=d.spice_level,
             allergens=d.allergens, allergen_status="KNOWN", prep_time_minutes=d.prep_minutes,
             import_batch_id=batch, source_payload=d.model_dump()) for d in dishes
    ])
    for table, expected in [(restaurants, len(venues)), (items, len(dishes))]:
        if db.scalar(select(func.count()).select_from(table)) != expected:
            raise ValueError(f"Unexpected persisted count in {table.name}")
    db.execute(batches.update().where(batches.c.id == batch).values(
        status="COMPLETED", completed_at=func.clock_timestamp()))
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    try:
        snapshot = load(args.source)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(len(snapshot[0]), "restaurants,", len(snapshot[1]), "dishes, 0 rejects", snapshot[2])
    if not args.dry_run:
        with engine.begin() as db:
            batch = save(db, *snapshot)
        print("Dataset already imported" if batch is None else f"Committed batch {batch}")
