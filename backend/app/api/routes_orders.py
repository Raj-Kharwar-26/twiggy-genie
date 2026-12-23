import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.api.routes_auth import current_principal
from app.api.routes_cart import Database, Owner
from app.db import SessionLocal
from app.checkout import place, preview
from app.lifecycle import cancel, track
from app.order_schemas import (
    Cancellation, CancelRequest, PlaceRequest, Preview, PreviewRequest, Receipt, Tracking,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


def order_updates(db, uid, oid, after):
    return db.execute(text("""
        SELECT e.id, e.to_status AS status, e.created_at AS at
        FROM orders o JOIN order_events e ON e.order_id=o.id
        WHERE o.user_id=:uid AND o.id=:oid AND e.id>:after
        ORDER BY e.id
    """), dict(uid=uid, oid=oid, after=after)).all()


def next_updates(authorization, uid, oid, after):
    # Release the connection between checks, and stop promptly on logout.
    with SessionLocal() as db:
        user, _ = current_principal(authorization, db)
        if user.id != uid:
            raise HTTPException(401)
        return order_updates(db, uid, oid, after)


@router.get("/{order_id}/events", response_class=StreamingResponse)
def order_events(order_id: UUID, request: Request, db: Database, user: Owner,
                 last_event_id: int = Header(default=0, ge=0, le=9223372036854775807)):
    rows = order_updates(db, user, order_id, 0)
    if not rows:
        raise HTTPException(404, "Order not found")
    if last_event_id and last_event_id not in {row.id for row in rows}:
        raise HTTPException(400, "Invalid order event cursor")
    terminal = {"DELIVERED", "CANCELLED"}
    if rows[-1].status in terminal and rows[-1].id == last_event_id:
        return Response(status_code=204)
    initial = [row for row in rows if row.id > last_event_id] if last_event_id else rows[-1:]
    authorization = request.headers["authorization"]
    db.close()

    async def stream():
        cursor = last_event_id
        batch = initial
        idle = 0
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            for event in batch:
                cursor = event.id
                data = json.dumps(dict(order_id=str(order_id), status=event.status, at=event.at.isoformat()))
                yield f"id: {cursor}\nevent: order_status\ndata: {data}\n\n"
                if event.status in terminal:
                    return
            idle = 0 if batch else idle + 1
            if idle >= 10:
                yield ": keep-alive\n\n"
                idle = 0
            await asyncio.sleep(1)
            try:
                batch = await asyncio.to_thread(next_updates, authorization, user, order_id, cursor)
            except HTTPException:
                yield 'event: session_expired\ndata: {}\n\n'
                return

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control":"private, no-store, no-transform",
                                      "X-Accel-Buffering":"no"})


@router.get("")
def order_history(db: Database, user: Owner):
    # Display the paid prices and destination even if the menu or profile changes.
    rows = db.execute(text("""
        SELECT o.id AS order_id, o.status, o.placed_at, o.total_paise,
               q.quote_snapshot -> 'summary' -> 'items' AS items,
               q.quote_snapshot -> 'summary' -> 'restaurant' AS restaurant,
               q.quote_snapshot -> 'summary' ->> 'delivery_address' AS delivery_address
        FROM orders o JOIN order_quotes q ON q.id=o.quote_id AND q.user_id=o.user_id
        WHERE o.user_id=:uid ORDER BY o.placed_at DESC
    """), {"uid": user})
    return [dict(row) for row in rows.mappings()]


@router.post("/preview")
def preview_order(payload: PreviewRequest, db: Database, user: Owner) -> Preview:
    return preview(db, user, payload)


@router.post("", status_code=201)
def place_order(payload: PlaceRequest, db: Database, user: Owner) -> Receipt:
    return place(db, user, payload)


@router.get("/{order_id}", response_model_exclude_none=True)
@router.get("/{order_id}/track", response_model_exclude_none=True)
def track_order(order_id: UUID, db: Database, user: Owner) -> Tracking:
    return track(db, user, order_id)


@router.post("/{order_id}/cancel")
def cancel_order(order_id: UUID, db: Database, user: Owner,
                 payload: CancelRequest = CancelRequest()) -> Cancellation:
    return cancel(db, user, order_id, payload.reason)
