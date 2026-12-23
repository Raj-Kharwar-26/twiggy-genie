from datetime import UTC, datetime, timedelta
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.cart import invalidate_quotes
from app.db import get_session
from app.models import AccessToken, User, UserProfile
from app.schemas import (
    EvalTokenRequest, EvalTokenResponse, LoginRequest, ProfileResponse,
    ProfileUpdate, SessionResponse, SignupRequest,
)
from app.security import hash_token

router = APIRouter(prefix="/api", tags=["identity"])
passwords = PasswordHasher()
dummy_hash = passwords.hash(secrets.token_urlsafe(32))


def current_principal(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> tuple[User, AccessToken]:
    scheme, separator, raw_token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not raw_token:
        raise HTTPException(status_code=401, detail="A bearer token is required")

    now = datetime.now(UTC)
    token = session.scalar(
        select(AccessToken).where(AccessToken.token_hash == hash_token(raw_token))
    )
    if token is None or token.revoked_at is not None or token.expires_at <= now:
        raise HTTPException(status_code=401, detail="Token is invalid or expired")
    user = session.get(User, token.user_id)
    if user is None or user.status != "ACTIVE":
        raise HTTPException(status_code=401, detail="Token is invalid or expired")
    return user, token


@router.post(
    "/eval/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an isolated evaluation user and bearer token",
)
def create_eval_token(
    payload: EvalTokenRequest, session: Session = Depends(get_session)
) -> EvalTokenResponse:
    if not settings.enable_eval_endpoint:
        raise HTTPException(status_code=404, detail="Not found")
    user = User(status="ACTIVE")
    session.add(user)
    session.flush()
    session.add(UserProfile(user_id=user.id, **profile_values(payload)))
    issued = issue_session(session, user, "evaluation")
    return EvalTokenResponse(token=issued.token)


def profile_values(payload: EvalTokenRequest | ProfileUpdate) -> dict:
    values = payload.model_dump(exclude_none=True)
    if "budget" in values:
        values["default_budget_paise"] = int(values.pop("budget") * 100)
    if "address" in values:
        values["address_line"] = values.pop("address")
    return values


def issue_session(session: Session, user: User, purpose: str) -> SessionResponse:

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=settings.access_token_ttl_hours)
    session.add(
        AccessToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            purpose=purpose,
            expires_at=expires_at,
        )
    )
    session.commit()
    return SessionResponse(token=raw_token, expires_at=expires_at)


@router.post("/auth/signup", status_code=201)
def signup(payload: SignupRequest, session: Session = Depends(get_session)) -> SessionResponse:
    user = session.scalar(
        insert(User)
        .values(email=payload.email.lower(), password_hash=passwords.hash(payload.password.get_secret_value()))
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    if user is None:
        raise HTTPException(409, "Email already registered")
    session.add(UserProfile(user_id=user.id, **profile_values(payload.profile)))
    return issue_session(session, user, "account")


@router.post("/auth/login")
def login(payload: LoginRequest, session: Session = Depends(get_session)) -> SessionResponse:
    user = session.scalar(select(User).where(User.email == payload.email.lower()))
    stored = user.password_hash if user else None
    try:
        passwords.verify(stored or dummy_hash, payload.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid email or password") from None
    if not user or not stored or user.status != "ACTIVE":
        raise HTTPException(401, "Invalid email or password")
    return issue_session(session, user, "account")


@router.patch("/me/profile")
def update_profile(
    payload: ProfileUpdate,
    principal: tuple[User, AccessToken] = Depends(current_principal),
    session: Session = Depends(get_session),
) -> ProfileResponse:
    profile = session.get(UserProfile, principal[0].id, with_for_update=True)
    if profile is None:
        raise HTTPException(404, "Profile not found")
    changes = profile_values(payload)
    if any(getattr(profile, key) != value for key, value in changes.items()):
        for key, value in changes.items():
            setattr(profile, key, value)
        profile.profile_version += 1
        invalidate_quotes(session, profile.user_id)
        session.commit()
    return profile_response(profile)


@router.get("/me", response_model=ProfileResponse, summary="Read the current profile")
def read_profile(
    principal: tuple[User, AccessToken] = Depends(current_principal),
    session: Session = Depends(get_session),
) -> ProfileResponse:
    user, _ = principal
    profile = session.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile_response(profile)


def profile_response(profile: UserProfile) -> ProfileResponse:
    return ProfileResponse(
        user_id=profile.user_id,
        display_name=profile.display_name,
        city=profile.city,
        address=profile.address_line,
        latitude=profile.latitude,
        longitude=profile.longitude,
        diet=profile.diet,
        allergens=profile.allergens,
        default_budget_paise=profile.default_budget_paise,
        profile_version=profile.profile_version,
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    principal: tuple[User, AccessToken] = Depends(current_principal),
    session: Session = Depends(get_session),
) -> None:
    _, token = principal
    token.revoked_at = datetime.now(UTC)
    session.commit()

