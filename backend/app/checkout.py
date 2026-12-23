from datetime import timedelta
import hmac
import json
import secrets

from sqlalchemy import text

from app.cart import cart_lines, invalidate_quotes, lock_cart, price_cart, reject
from app.catalogue import origin, travel_minutes
from app.order_schemas import Preview, Receipt
from app.security import hash_token


def now(db):
    return db.scalar(text("SELECT clock_timestamp()"))


def snapshot(db, active, profile, approved):
    lines = cart_lines(db, active)
    if not lines:
        reject(409, "CART_EMPTY", "Add a dish before checkout")
    cart, rows = price_cart(db, profile, lines, active.constraints, active.version,
                            active.restaurant_id, stage=approved is not None)
    total = cart.total_paise
    if approved is not None and approved != total:
        reject(422, "BUDGET_EXCEEDED", "Approval must match the current total",
               **cart.model_dump(), requires_high_value_ack=total > 200000)
    location = origin(db, profile)
    if profile.latitude is None or profile.longitude is None:
        address = f"Simulated city centre, {profile.city}"
    else:
        address = profile.address_line
    if not address or len(address) > 256:
        reject(422, "INVALID_ARGUMENT", "Supply a delivery address of 1 to 256 characters")
    eta = travel_minutes(location, rows[0]) + max(r.prep_minutes for r in rows)
    summary = dict(**cart.model_dump(), delivery_address=address, eta_minutes=eta,
                   requires_high_value_ack=total > 200000)
    destination = dict(address=address, city=profile.city, latitude=location[0], longitude=location[1])
    return dict(summary=summary, destination=destination), rows


def preview(db, uid, payload):
    active, profile = lock_cart(db, uid)
    data, _ = snapshot(db, active, profile, payload.approved_total_paise)
    invalidate_quotes(db, uid)
    secret = secrets.token_urlsafe(32)
    expires = now(db) + timedelta(minutes=5)
    result = Preview(**data["summary"], confirmation_id=secret, expires_at=expires)
    db.execute(text("""
        INSERT INTO order_quotes(user_id,cart_id,cart_version,profile_version,
            confirmation_hash,quote_snapshot,approved_total_paise,expires_at)
        VALUES (:uid,:cart,:version,:profile,:digest,CAST(:data AS jsonb),:approved,:expires)
    """), dict(uid=uid, cart=active.id, version=active.version, profile=profile.profile_version,
               digest=hash_token(secret), data=json.dumps(data),
               approved=payload.approved_total_paise, expires=expires))
    db.commit()
    return result


def invalid():
    reject(409, "CONFIRMATION_INVALID", "Request a new order preview")


def verify_challenge(db, quote, payload, total, key):
    if total <= 200000:
        if payload.challenge_id:
            invalid()
        return
    if not quote.challenge_hash:
        if payload.challenge_id:
            invalid()
        challenge = secrets.token_urlsafe(32)
        db.execute(text("""
            UPDATE order_quotes SET challenge_hash=:digest, challenge_expires_at=expires_at,
                challenge_key_hash=:key WHERE id=:id
        """), dict(digest=hash_token(challenge), key=key, id=quote.id))
        # The challenge must survive the HTTP 409 response. No order has been written.
        db.commit()
        reject(409, "HIGH_VALUE_CONFIRMATION_REQUIRED", "Confirm this total again",
               total_paise=total, challenge_id=challenge)
    if (not payload.challenge_id or quote.challenge_expires_at <= now(db)
            or not hmac.compare_digest(quote.challenge_hash, hash_token(payload.challenge_id))):
        invalid()
    if key and key == quote.challenge_key_hash:
        reject(409, "IDEMPOTENCY_CONFLICT", "Use a fresh key for the second confirmation")


def place(db, uid, payload):
    active, profile = lock_cart(db, uid)
    key = hash_token(payload.idempotency_key) if payload.idempotency_key else None
    digest = hmac.digest(bytes.fromhex(hash_token(payload.confirmation_id)),
                         (payload.challenge_id or "").encode(), "sha256").hex()
    if key:
        prior = db.execute(text("""
            SELECT id, total_paise, request_digest FROM orders
            WHERE user_id=:uid AND idempotency_key_hash=:key
        """), dict(uid=uid, key=key)).one_or_none()
        if prior:
            if not hmac.compare_digest(prior.request_digest, digest):
                reject(409, "IDEMPOTENCY_CONFLICT", "Key already used for another request")
            return Receipt(order_id=prior.id, status="PLACED", total_paise=prior.total_paise)
    quote = db.execute(text("""
        SELECT * FROM order_quotes WHERE user_id=:uid AND confirmation_hash=:digest FOR UPDATE
    """), dict(uid=uid, digest=hash_token(payload.confirmation_id))).one_or_none()
    if not quote:
        invalid()
    if quote.consumed_at:
        reject(409, "CONFIRMATION_ALREADY_USED", "Confirmation already used")
    if quote.expires_at <= now(db):
        reject(409, "CONFIRMATION_EXPIRED", "Request a fresh preview")
    if (quote.invalidated_at or not active or active.id != quote.cart_id
            or active.version != quote.cart_version or profile.profile_version != quote.profile_version):
        invalid()
    data, rows = snapshot(db, active, profile, quote.approved_total_paise)
    if data != quote.quote_snapshot:
        invalid()
    summary = data["summary"]
    total = summary["total_paise"]
    verify_challenge(db, quote, payload, total, key)
    placed = now(db)
    if placed >= quote.expires_at:
        reject(409, "CONFIRMATION_EXPIRED", "Request a fresh preview")
    db.execute(text("UPDATE order_quotes SET consumed_at=:at WHERE id=:id"),
               dict(at=placed, id=quote.id))
    oid = db.scalar(text("""
        INSERT INTO orders(user_id,quote_id,restaurant_id,status,delivery_address_snapshot,
            subtotal_paise,fees_paise,tax_paise,total_paise,placed_at,next_transition_at,
            idempotency_key_hash,request_digest)
        VALUES (:uid,:quote,:venue,'PLACED',CAST(:destination AS jsonb),:subtotal,:fees,:tax,
                :total,:at,:due,:key,:digest) RETURNING id
    """), dict(uid=uid, quote=quote.id, venue=active.restaurant_id,
               destination=json.dumps(data["destination"]), subtotal=summary["subtotal_paise"],
               fees=summary["fees_paise"], tax=summary["tax_paise"], total=total,
               at=placed, due=placed+timedelta(seconds=15), key=key, digest=digest if key else None))
    db.execute(text("""
        INSERT INTO order_items(order_id,dish_id,dish_name_snapshot,quantity,unit_price_paise,
                                line_total_paise,attributes_snapshot)
        VALUES (:oid,:dish,:name,:quantity,:unit_price_paise,:line_total_paise,CAST(:attrs AS jsonb))
    """), [dict(**line, oid=oid, dish=row.dish_uuid, attrs=json.dumps(dict(
        source_id=row.dish_id, veg_type=row.veg_type, allergens=row.allergens,
        allergen_status=row.allergen_status, jain_friendly=row.jain_friendly,
        spice_level=row.spice_level))) for line, row in zip(summary["items"], rows, strict=True)])
    db.execute(text("""
        INSERT INTO order_events(order_id,to_status,actor_type,created_at)
        VALUES (:oid,'PLACED','USER',:at)
    """), dict(oid=oid, at=placed))
    db.execute(text("""
        UPDATE carts SET status='CHECKED_OUT', updated_at=now() WHERE id=:id AND user_id=:uid
    """), dict(id=active.id, uid=uid))
    db.commit()
    return Receipt(order_id=oid, status="PLACED", total_paise=total)
