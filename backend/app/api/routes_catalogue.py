from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api.routes_auth import current_principal
from app.catalogue import Menu, Results, Search, menus, search
from app.db import get_session
from app.models import UserProfile

router = APIRouter(prefix="/api/restaurants", tags=["catalogue"])
Database = Annotated[Session, Depends(get_session)]


def current_profile(db: Database, principal=Depends(current_principal)) -> UserProfile:
    profile = db.get(UserProfile, principal[0].id)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    return profile


Profile = Annotated[UserProfile, Depends(current_profile)]


@router.get("", response_model_exclude_none=True)
def restaurants(filters: Annotated[Search, Query()], profile: Profile, db: Database) -> Results:
    return search(db, profile, filters)


@router.get("/menus")
def city_menus(profile: Profile, db: Database) -> list[Menu]:
    return [Menu(restaurant=venue, items=items)
            for venue, _, items in menus(db, profile, filters=Search())]


@router.get("/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: Annotated[str, Path(pattern=r"^R[0-9]{3}$")],
    profile: Profile, db: Database,
) -> Menu:
    result = next(menus(db, profile, restaurant_id=restaurant_id), None)
    if result is None:
        raise HTTPException(404, "Restaurant not found")
    venue, _, items = result
    return Menu(restaurant=venue, items=items)
