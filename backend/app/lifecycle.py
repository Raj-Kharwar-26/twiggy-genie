from datetime import timedelta
from sqlalchemy import text

from app.cart import reject
from app.checkout import now
from app.order_schemas import Cancellation, Tracking

NEXT = {"PLACED": "ACCEPTED", "ACCEPTED": "PREPARING",
        "PREPARING": "OUT_FOR_DELIVERY", "OUT_FOR_DELIVERY": "DELIVERED"}


def transition(db, order, status, at, reason=None):
    due = at + timedelta(seconds=15) if status in NEXT else None
    db.execute(text("""
        UPDATE orders SET status=:status, next_transition_at=:due WHERE id=:oid
    """), dict(status=status, due=due, oid=order.id))
    db.execute(text("""
        INSERT INTO order_events(order_id,from_status,to_status,actor_type,created_at,reason)
        VALUES (:oid,:old,:new,:actor,:at,:reason)
    """), dict(oid=order.id, old=order.status, new=status, at=at, reason=reason,
               actor="USER" if status == "CANCELLED" else "WORKER"))


def advance_due(db, *, order_id=None):
    orders = db.execute(text("""
        SELECT id, status, next_transition_at FROM orders
        WHERE next_transition_at <= clock_timestamp()
          AND (CAST(:oid AS uuid) IS NULL OR id=CAST(:oid AS uuid))
        ORDER BY next_transition_at LIMIT 100 FOR UPDATE SKIP LOCKED
    """), {"oid": order_id}).all()
    for order in orders:
        transition(db, order, NEXT[order.status], order.next_transition_at)
    return len(orders)


def owned_order(db, uid, oid, lock):
    order = db.execute(text("""
        SELECT id, status, total_paise, next_transition_at FROM orders
        WHERE user_id=:uid AND id=:oid
    """ + lock), dict(uid=uid, oid=oid)).one_or_none()
    if not order:
        reject(404, "RESOURCE_NOT_FOUND", "Order not found")
    return order


def track(db, uid, oid):
    order = owned_order(db, uid, oid, " FOR SHARE")
    events = db.execute(text("""
        SELECT to_status AS status, created_at AS at FROM order_events
        WHERE order_id=:oid ORDER BY id
    """), dict(oid=oid)).mappings().all()
    return Tracking(order_id=oid, status=order.status, total_paise=order.total_paise,
                    timeline=events, next_update_at=order.next_transition_at)


def cancel(db, uid, oid, reason):
    order = owned_order(db, uid, oid, " FOR UPDATE")
    if order.status not in ("PLACED", "ACCEPTED"):
        reject(409, "ORDER_NOT_CANCELLABLE", "Cancellation is no longer available")
    transition(db, order, "CANCELLED", now(db), reason)
    db.commit()
    return Cancellation(order_id=oid)
