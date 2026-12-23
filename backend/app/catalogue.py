from itertools import groupby
from math import asin, ceil, cos, radians, sin, sqrt

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.schemas import Budget, City


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    city: City | None = None
    query: str | None = Field(None, min_length=1, max_length=256)
    cuisine: str | None = Field(None, min_length=1, max_length=256)
    veg_only: bool = False
    min_rating: float = Field(0, ge=0, le=5)
    min_price: Budget | None = None
    max_price: Budget | None = None
    max_eta_minutes: int | None = Field(None, ge=1, le=1440)
    open_now: bool = True
    limit: int = Field(10, ge=1, le=50)
    cursor: str | None = Field(None, pattern=r"^R[0-9]{3}$")


class Restaurant(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool


class Item(BaseModel):
    dish_id: str
    name: str
    price_paise: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    allergen_status: str
    spice_level: int
    prep_minutes: int
    rating: float
    is_available: bool
    eligible: bool
    reasons: list[str]
    eta_minutes: int


class Match(Restaurant):
    travel_minutes: int
    match: Item


class Results(BaseModel):
    restaurants: list[Match]
    next_cursor: str | None = None


class Menu(BaseModel):
    restaurant: Restaurant
    items: list[Item]


def origin(db, profile):
    if profile.latitude is not None and profile.longitude is not None:
        return profile.latitude, profile.longitude
    lat, lng = db.execute(text(
        "SELECT avg(latitude), avg(longitude) FROM restaurants WHERE city=:city"
    ), {"city": profile.city}).one()
    if lat is None:
        raise HTTPException(503, "Catalogue unavailable")
    return float(lat), float(lng)


def travel_minutes(start, row):
    lat, lng = map(radians, start)
    dest, end = radians(row.latitude), radians(row.longitude)
    a = sin((dest-lat)/2)**2 + cos(lat)*cos(dest)*sin((end-lng)/2)**2
    return ceil(2 * 6371 * asin(min(1, sqrt(a))) * 60 / 25)


def item(row, profile, travel):
    reasons = []
    if not row.is_open:
        reasons.append("RESTAURANT_CLOSED")
    if not row.is_available:
        reasons.append("DISH_UNAVAILABLE")
    diets = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"},
             "nonveg": {"veg", "egg", "nonveg"}}
    if row.veg_type not in diets.get(profile.diet, set()) or (
        profile.diet == "jain" and not row.jain_friendly
    ):
        reasons.append("DIET_RESTRICTION")
    if profile.allergens and (row.allergen_status != "KNOWN" or row.allergens is None):
        reasons.append("ALLERGEN_DATA_UNKNOWN")
    if set(profile.allergens).intersection(row.allergens or []):
        reasons.append("ALLERGEN_RESTRICTION")
    if row.price_paise > profile.default_budget_paise:
        reasons.append("BUDGET_EXCEEDED")
    return Item(
        dish_id=row.dish_id, name=row.dish_name, price_paise=row.price_paise,
        veg_type=row.veg_type, jain_friendly=row.jain_friendly,
        allergens=row.allergens or [], allergen_status=row.allergen_status,
        spice_level=row.spice_level, prep_minutes=row.prep_minutes,
        rating=row.dish_rating, is_available=row.is_available, eligible=not reasons,
        reasons=reasons, eta_minutes=travel + row.prep_minutes,
    )


CATALOGUE_SQL = """
        SELECT r.id venue_uuid, d.id dish_uuid,
               r.source_id restaurant_id, r.name, r.city, r.cuisines[1] cuisine,
               r.rating, r.is_open, r.latitude, r.longitude,
               d.source_id dish_id, d.name dish_name, d.price_paise, d.veg_type,
               d.is_jain_friendly jain_friendly, d.allergens, d.allergen_status,
               d.spice_level, d.prep_time_minutes prep_minutes, d.rating dish_rating,
               d.is_available
        FROM restaurants r JOIN dishes d ON d.restaurant_id = r.id
    """


def menus(db, profile, *, restaurant_id=None, filters=None):
    start = origin(db, profile)
    sql = CATALOGUE_SQL
    if restaurant_id:
        sql += " WHERE r.source_id=:rid"
        params = {"rid": restaurant_id}
    else:
        sql += " WHERE r.city=:city AND r.rating>=:minimum"
        params = {"city": filters.city or profile.city, "minimum": filters.min_rating}
        if filters.open_now:
            sql += " AND r.is_open"
    sql += " ORDER BY r.rating DESC, r.source_id, d.source_id"
    rows = db.execute(text(sql), params)
    for _, group in groupby(rows, key=lambda r: r.restaurant_id):
        dishes = list(group)
        row = dishes[0]
        travel = travel_minutes(start, row)
        venue = Restaurant.model_validate(row, from_attributes=True)
        yield venue, travel, [item(d, profile, travel) for d in dishes]


def is_dessert(name):
    return name.casefold().split(" (")[0] in {
        "fruit custard", "peanut chikki", "gulab jamun", "chocolate brownie", "rasmalai"
    }


def search(db, profile, filters, *, min_spice=0, max_spice=5):
    matches = []
    query = (filters.query or "").casefold()
    for venue, travel, dishes in menus(db, profile, filters=filters):
        if filters.cuisine and filters.cuisine.casefold() != venue.cuisine.casefold():
            continue
        venue_match = query in venue.name.casefold() or query in venue.cuisine.casefold()
        candidates = [
            d for d in dishes
            if (d.eligible or (not filters.open_now and d.reasons == ["RESTAURANT_CLOSED"]))
            and (is_dessert(d.name) if query in {"dessert","desserts","sweet","sweets","mithai"}
                 else venue_match or query in d.name.casefold())
            and (not filters.veg_only or d.veg_type == "veg")
            and min_spice <= d.spice_level <= max_spice
            and (filters.min_price is None or d.price_paise >= filters.min_price * 100)
            and (filters.max_price is None or d.price_paise <= filters.max_price * 100)
            and (filters.max_eta_minutes is None or d.eta_minutes <= filters.max_eta_minutes)
        ]
        if candidates:
            fastest = min(candidates, key=lambda d: (d.eta_minutes, d.dish_id))
            matches.append(Match(**venue.model_dump(), travel_minutes=travel, match=fastest))
    if filters.cursor:
        ids = [v.restaurant_id for v in matches]
        if filters.cursor not in ids:
            raise HTTPException(422, "Invalid cursor for these filters")
        matches = matches[ids.index(filters.cursor)+1:]
    page = matches[:filters.limit]
    return Results(restaurants=page, next_cursor=page[-1].restaurant_id if len(matches)>len(page) else None)
