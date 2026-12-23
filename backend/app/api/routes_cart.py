from uuid import UUID
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.routes_auth import current_principal
from app.db import get_session
from app.cart import cart_operation
from app.cart_schemas import Cart, DishId, Edit, Quantity, SetQuantity, Version

router = APIRouter(prefix="/api/cart", tags=["cart"])
Database = Annotated[Session, Depends(get_session)]
Revision = Annotated[Version | None, Query()]
Stage = Annotated[bool, Header(alias="X-Stage-Over-Budget")]


class Replacement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    items: dict[DishId, Quantity] = Field(min_length=1, max_length=99)
    expected_version: Version


def owner(principal=Depends(current_principal)):
    return principal[0].id


Owner = Annotated[UUID, Depends(owner)]


@router.put("", response_model_exclude_none=True)
def replace_cart(payload: Replacement, db: Database, user: Owner, stage: Stage = False) -> Cart:
    return cart_operation(db, user, clear=True, replacement=payload.items,
                          expected_version=payload.expected_version, stage=stage)


@router.get("", response_model_exclude_none=True)
def view_cart(db: Database, user: Owner) -> Cart:
    return cart_operation(db, user)


@router.post("/items", response_model_exclude_none=True)
def edit_cart(payload: Edit, db: Database, user: Owner, stage: Stage = False) -> Cart:
    return cart_operation(db, user, edit=payload, expected_version=payload.expected_version, stage=stage)


@router.patch("/items/{item_id}", response_model_exclude_none=True)
def set_quantity(item_id: DishId, payload: SetQuantity, db: Database, user: Owner,
                 expected_version: Revision = None, stage: Stage = False) -> Cart:
    edit = Edit(operation="set", dish_id=item_id, quantity=payload.quantity)
    return cart_operation(db, user, edit=edit, expected_version=expected_version, stage=stage)


@router.delete("/items/{item_id}", response_model_exclude_none=True)
def remove_item(item_id: DishId, db: Database, user: Owner,
                expected_version: Revision = None) -> Cart:
    edit = Edit(operation="remove", dish_id=item_id)
    return cart_operation(db, user, edit=edit, expected_version=expected_version)


@router.delete("", response_model_exclude_none=True)
def clear_cart(db: Database, user: Owner, expected_version: Revision = None) -> Cart:
    return cart_operation(db, user, clear=True, expected_version=expected_version)
