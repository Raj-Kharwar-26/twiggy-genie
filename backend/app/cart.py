import json
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import text

from app.cart_schemas import Cart, Edit, Line
from app.catalogue import CATALOGUE_SQL, Restaurant, item, origin, travel_minutes
from app.models import UserProfile


def reject(status, code, message, **details):
    raise HTTPException(status, {"code": code, "message": message, "details": details})


# Each successive diet permits a superset of the previous diet.
DIETS = ("jain", "veg", "eggetarian", "nonveg")


def tighten(current, requested):
    result = dict(current)
    for key, value in requested.model_dump(exclude_unset=True).items():
        if key == "allergens":
            value = sorted(set(current.get(key, [])) | set(value))
        elif key == "diet":
            value = min(current.get(key, "nonveg"), value, key=DIETS.index)
        elif key == "budget":
            value = float(min(Decimal(str(current.get(key, value))), value))
        elif key == "min_spice":
            value = max(current.get(key, 0), value)
        else:
            value = min(current.get(key, value), value)
        result[key] = value
    if result.get("min_spice", 0) > result.get("max_spice", 5):
        reject(422, "INVALID_ARGUMENT", "Spice limits do not overlap")
    return result


def apply_edit(lines, edit):
    key = edit.dish_id
    target = edit.replace_dish_id or key
    if edit.operation != "add" and target not in lines:
        reject(404, "RESOURCE_NOT_FOUND", "Cart item not found")
    if edit.operation == "remove":
        del lines[key]
        return
    if edit.operation == "replace":
        if key in lines:
            reject(409, "STATE_CONFLICT", "Replacement already in cart")
        previous = lines.pop(target)
        quantity = edit.quantity or previous
    elif edit.operation == "set":
        quantity = edit.quantity
    else:
        quantity = lines.get(key, 0) + (edit.quantity or 1)
    if quantity > 99:
        reject(422, "INVALID_ARGUMENT", "Maximum quantity per dish is 99")
    lines[key] = quantity


def price_cart(db, profile, lines, rules, version, restaurant_id, stage):
    rows = []
    venue = None
    items = []
    if lines:
        rows = db.execute(text(CATALOGUE_SQL + """
            WHERE d.source_id = ANY(:ids) ORDER BY d.source_id FOR SHARE OF r,d
        """), {"ids": sorted(lines)}).all()
        if len(rows) != len(lines):
            reject(404, "RESOURCE_NOT_FOUND", "Dish not found")
        venue = Restaurant.model_validate(rows[0], from_attributes=True)
        if any(row.venue_uuid != (restaurant_id or rows[0].venue_uuid) for row in rows):
            reject(409, "RESTAURANT_MISMATCH", "Clear the cart before switching restaurants")
        if venue.city != profile.city:
            reject(403, "CITY_MISMATCH", "Restaurant is outside your delivery city")
        travel = travel_minutes(origin(db, profile), rows[0])
        policy = SimpleNamespace(
            diet=min(profile.diet, rules.get("diet", "nonveg"), key=DIETS.index),
            allergens=set(profile.allergens).union(rules.get("allergens", [])),
            default_budget_paise=profile.default_budget_paise,
        )
        for row in rows:
            dish = item(row, policy, travel)
            for reason in dish.reasons:
                if reason != "BUDGET_EXCEEDED":
                    reject(403, reason, "Dish is ineligible for this cart", dish_id=dish.dish_id)
            if not rules.get("min_spice", 0) <= dish.spice_level <= rules.get("max_spice", 5):
                reject(403, "SPICE_RESTRICTION", "Dish exceeds spice limits", dish_id=dish.dish_id)
            if "max_eta_minutes" in rules and dish.eta_minutes > rules["max_eta_minutes"]:
                reject(403, "ETA_EXCEEDED", "Delivery exceeds the time limit", eta_minutes=dish.eta_minutes)
            quantity = lines[dish.dish_id]
            items.append(Line(dish_id=dish.dish_id, name=dish.name, quantity=quantity,
                              unit_price_paise=dish.price_paise, line_total_paise=dish.price_paise * quantity))
    total = sum(line.line_total_paise for line in items)
    cart = Cart(cart_version=version, restaurant=venue, items=items, constraints=rules,
                subtotal_paise=total, total_paise=total)
    hard = int(Decimal(str(rules["budget"])) * 100) if "budget" in rules else None
    over_cap = hard is not None and total > hard
    if over_cap or (total > profile.default_budget_paise and not stage):
        reject(422, "BUDGET_EXCEEDED", "Cart exceeds the order limit" if over_cap else
               "Cart exceeds your saved budget", **cart.model_dump(exclude_none=True),
               budget_paise=hard if over_cap else profile.default_budget_paise,
               can_stage=not over_cap, requires_high_value_ack=total > 200_000)
    return cart, rows


def lock_cart(db, user_id):
    # Serialize even the very first edit, when no active cart exists to lock.
    db.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), {"uid": user_id})
    active = db.execute(text("""
        SELECT id, restaurant_id, version, constraints FROM carts
        WHERE user_id=:uid AND status='ACTIVE' FOR UPDATE
    """), {"uid": user_id}).one_or_none()
    profile = db.get(UserProfile, user_id, with_for_update=True)
    if profile is None:
        reject(404, "RESOURCE_NOT_FOUND", "Profile not found")
    return active, profile


def cart_lines(db, active):
    lines = {}
    if active:
        lines = dict(db.execute(text("""
            SELECT d.source_id, ci.quantity FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id
            WHERE ci.cart_id=:cid
        """), {"cid": active.id}).all())
    return lines


def invalidate_quotes(db, user_id):
    db.execute(text("""
        UPDATE order_quotes SET invalidated_at=clock_timestamp()
        WHERE user_id=:uid AND consumed_at IS NULL AND invalidated_at IS NULL
    """), {"uid": user_id})


def cart_operation(db, user_id, *, edit: Edit | None = None, clear=False,
                   expected_version=None, stage=False, replacement=None):
    active, profile = lock_cart(db, user_id)
    version = active.version if active else 0
    if expected_version is not None and version != expected_version:
        reject(409, "CART_VERSION_CHANGED", "Refresh your cart before editing", cart_version=version)
    rules = active.constraints if active and not clear else {}
    lines = {} if clear else cart_lines(db, active)
    if replacement is not None:
        lines = replacement
    if edit:
        apply_edit(lines, edit)
        rules = tighten(rules, edit.constraints)
    writing = clear or edit is not None
    cart, rows = price_cart(db, profile, lines, rules, version + int(writing),
                            active.restaurant_id if active and not clear else None, stage or not writing)
    if not writing:
        return cart
    params = dict(uid=user_id, rid=rows[0].venue_uuid if rows else None,
                  rules=json.dumps(rules), version=cart.cart_version)
    cid = db.scalar(text("""
        INSERT INTO carts (user_id, restaurant_id, constraints, version)
        VALUES (:uid, :rid, CAST(:rules AS jsonb), :version)
        ON CONFLICT (user_id) WHERE status='ACTIVE' DO UPDATE SET
            restaurant_id=excluded.restaurant_id, constraints=excluded.constraints,
            version=excluded.version, updated_at=now()
        RETURNING id
    """), params)
    db.execute(text("""
        DELETE FROM cart_items WHERE cart_id=:cid AND NOT (dish_id = ANY(CAST(:ids AS uuid[])))
    """), {"cid": cid, "ids": [r.dish_uuid for r in rows]})
    if rows:
        db.execute(text("""
            INSERT INTO cart_items (cart_id, dish_id, quantity, unit_price_paise)
            VALUES (:cid, :did, :qty, :price)
            ON CONFLICT (cart_id, dish_id) DO UPDATE SET quantity=excluded.quantity,
                unit_price_paise=excluded.unit_price_paise, updated_at=now()
        """), [dict(cid=cid, did=r.dish_uuid, qty=lines[r.dish_id], price=r.price_paise) for r in rows])
    invalidate_quotes(db, user_id)
    db.commit()
    return cart
