"""Validate the supplied v1 files without modifying them."""
import csv
import json
import re
from pathlib import Path
from collections import Counter
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "1797832421911-twiggy_genie_v1/twiggy_genie_v1"
DOCS = ROOT / "Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def compare(name, prefix, width, size):
    rows = read(DATA / f"{name}.json")
    expected = {f"{prefix}{i:0{width}}" for i in range(1, size + 1)}
    records = {row["id"]: row for row in rows}
    assert len(rows) == size and records.keys() == expected, name
    with (DATA / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["id"]
            expected.remove(key)
            original = records[key]
            assert row.keys() == original.keys()
            for field, value in original.items():
                cell = row[field]
                if isinstance(value, list):
                    assert cell == ";".join(value), (key, field)
                elif isinstance(value, float):
                    assert float(cell) == value, (key, field)
                else:
                    assert cell == str(value), (key, field)
    assert not expected
    return records


restaurants = compare("restaurants", "R", 3, 120)
dishes = compare("dishes", "D", 4, 3000)
intents = read(DATA / "intents.json")
assert len(intents) == 40 and {i["id"] for i in intents} == set(range(1, 41))
assert all(i["text"] and i["profile"] and i["expect"] for i in intents)
assert Counter(d["restaurant_id"] for d in dishes.values()) == Counter(dict.fromkeys(restaurants, 25))
cities = Counter(r["city"] for r in restaurants.values())
assert len(cities) == 6 and set(cities.values()) == {20}
assert sum(not r["is_open"] for r in restaurants.values()) == 9
assert sum(d["allergens"] == [] for d in dishes.values()) == 875
assert {r["id"] for r in restaurants.values() if not r["description"].endswith("cooked fresh.")} == {
    "R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
assert sum(d["spice_level"] == 0 for d in dishes.values()) == 430
for dish in dishes.values():
    assert dish["veg_type"] in ("veg", "egg", "nonveg")
    assert not dish["jain_friendly"] or dish["veg_type"] == "veg"
    assert type(dish["price"]) is int and dish["price"] >= 0
    assert dish["spice_level"] in range(0, 6)
    assert isinstance(dish["allergens"], list)
    assert set(dish["allergens"]) <= set("egg peanut dairy gluten shellfish soy tree_nut".split())
for name in read(DOCS / "DOCUMENT_INDEX.json")["documents"]:
    path = DOCS / name
    assert path.is_file(), path
    if path.suffix == ".md":
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
            assert (path.parent / link).is_file(), (name, link)
ElementTree.parse(DOCS / "SYSTEM_ARCHITECTURE.svg")
print("Verified CSV/JSON parity, 120 restaurants, 3000 dishes, 40 intents, index, links and SVG syntax.")
