from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes_auth import current_principal
from app.cart import cart_operation
from app.cart_schemas import Edit
from app.db import get_session

router = APIRouter(prefix="/api/groups", tags=["group orders"])
Database = Annotated[Session, Depends(get_session)]


class SuggestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: int = Field(strict=True, ge=1, le=99)


def user_id(principal=Depends(current_principal)):
    return principal[0].id


UserId = Annotated[UUID, Depends(user_id)]


def room_view(db: Session, room_id: UUID, uid: UUID):
    room = db.execute(text("""
        SELECT gr.id, gr.host_user_id, gr.status,
               COALESCE(hp.display_name, 'Host') host_name
        FROM group_rooms gr JOIN group_members mine ON mine.room_id=gr.id AND mine.user_id=:uid
        JOIN user_profiles hp ON hp.user_id=gr.host_user_id
        WHERE gr.id=:rid
    """), {"rid": room_id, "uid": uid}).mappings().one_or_none()
    if room is None:
        raise HTTPException(404, "Group room not found")
    members = db.execute(text("""
        SELECT gm.user_id, COALESCE(up.display_name, 'Guest') display_name
        FROM group_members gm JOIN user_profiles up ON up.user_id=gm.user_id
        WHERE gm.room_id=:rid ORDER BY gm.joined_at
    """), {"rid": room_id}).mappings().all()
    suggestions = db.execute(text("""
        SELECT gs.id, d.source_id dish_id, d.name, gs.quantity, gs.status,
               COALESCE(up.display_name, 'Guest') contributor_name
        FROM group_suggestions gs JOIN dishes d ON d.id=gs.dish_id
        JOIN user_profiles up ON up.user_id=gs.user_id
        WHERE gs.room_id=:rid ORDER BY gs.created_at
    """), {"rid": room_id}).mappings().all()
    return {
        "id": str(room.id), "host_user_id": str(room.host_user_id),
        "host_name": room.host_name, "status": room.status,
        "is_host": room.host_user_id == uid,
        "members": [{"user_id": str(m.user_id), "display_name": m.display_name,
                     "is_host": m.user_id == room.host_user_id} for m in members],
        "suggestions": [{"id": str(s.id), "dish_id": s.dish_id, "name": s.name,
                         "quantity": s.quantity, "status": s.status,
                         "contributor_name": s.contributor_name} for s in suggestions],
    }


@router.post("")
def create_room(db: Database, uid: UserId):
    rid = uuid4()
    db.execute(text("INSERT INTO group_rooms(id,host_user_id) VALUES (:rid,:uid)"),
               {"rid": rid, "uid": uid})
    db.execute(text("INSERT INTO group_members(room_id,user_id) VALUES (:rid,:uid)"),
               {"rid": rid, "uid": uid})
    db.commit()
    return room_view(db, rid, uid)


@router.post("/{room_id}/join")
def join_room(room_id: UUID, db: Database, uid: UserId):
    status = db.scalar(text("SELECT status FROM group_rooms WHERE id=:rid"), {"rid": room_id})
    if status is None:
        raise HTTPException(404, "Group room not found")
    if status != "OPEN":
        raise HTTPException(409, "This group order is closed")
    db.execute(text("""
        INSERT INTO group_members(room_id,user_id) VALUES (:rid,:uid)
        ON CONFLICT (room_id,user_id) DO NOTHING
    """), {"rid": room_id, "uid": uid})
    db.commit()
    return room_view(db, room_id, uid)


@router.get("/{room_id}")
def get_room(room_id: UUID, db: Database, uid: UserId):
    return room_view(db, room_id, uid)


@router.post("/{room_id}/suggestions")
def suggest(room_id: UUID, payload: SuggestionInput, db: Database, uid: UserId):
    member = db.scalar(text("""
        SELECT gr.status FROM group_rooms gr JOIN group_members gm ON gm.room_id=gr.id
        WHERE gr.id=:rid AND gm.user_id=:uid
    """), {"rid": room_id, "uid": uid})
    if member is None:
        raise HTTPException(404, "Join this group order before suggesting dishes")
    if member != "OPEN":
        raise HTTPException(409, "This group order is closed")
    dish = db.execute(text("""
        SELECT id FROM dishes WHERE source_id=:dish_id AND is_available
    """), {"dish_id": payload.dish_id}).scalar_one_or_none()
    if dish is None:
        raise HTTPException(404, "Dish is not available")
    db.execute(text("""
        INSERT INTO group_suggestions(id,room_id,user_id,dish_id,quantity)
        VALUES (:id,:rid,:uid,:did,:qty)
    """), {"id": uuid4(), "rid": room_id, "uid": uid, "did": dish,
           "qty": payload.quantity})
    db.commit()
    return room_view(db, room_id, uid)


@router.post("/{room_id}/suggestions/{suggestion_id}/accept")
def accept(room_id: UUID, suggestion_id: UUID, db: Database, uid: UserId):
    suggestion = db.execute(text("""
        SELECT gs.id, d.source_id dish_id, gs.quantity
        FROM group_suggestions gs JOIN group_rooms gr ON gr.id=gs.room_id
        JOIN dishes d ON d.id=gs.dish_id
        WHERE gr.id=:rid AND gr.host_user_id=:uid AND gr.status='OPEN'
          AND gs.id=:sid AND gs.status='PENDING'
        FOR UPDATE OF gs
    """), {"rid": room_id, "uid": uid, "sid": suggestion_id}).mappings().one_or_none()
    if suggestion is None:
        raise HTTPException(404, "Pending suggestion not found")
    db.execute(text("UPDATE group_suggestions SET status='ADDED' WHERE id=:sid"),
               {"sid": suggestion_id})
    try:
        basket = cart_operation(db, uid, edit=Edit(dish_id=suggestion.dish_id,
            quantity=suggestion.quantity, operation="add"))
    except Exception:
        db.rollback()
        raise
    return {"room": room_view(db, room_id, uid), "cart": basket}


@router.post("/{room_id}/close")
def close_room(room_id: UUID, db: Database, uid: UserId):
    updated = db.execute(text("""
        UPDATE group_rooms SET status='CLOSED'
        WHERE id=:rid AND host_user_id=:uid AND status='OPEN' RETURNING id
    """), {"rid": room_id, "uid": uid}).scalar_one_or_none()
    if updated is None:
        raise HTTPException(404, "Open group room not found")
    db.commit()
    return room_view(db, room_id, uid)
