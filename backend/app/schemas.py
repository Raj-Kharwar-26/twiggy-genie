from datetime import datetime
from decimal import Decimal
from uuid import UUID

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator, model_validator

City = Literal["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Budget = Annotated[Decimal, Field(ge=0, le=10_000_000, decimal_places=2)]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180)]


class ProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("allergens", check_fields=False)
    @classmethod
    def canonical_allergens(cls, values: list[str]) -> list[str]:
        aliases = {"peanuts": "peanut", "tree nuts": "tree_nut", "tree nut": "tree_nut"}
        allowed = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
        normalized = [aliases.get(value.strip().lower(), value.strip().lower()) for value in values]
        if any(value not in allowed for value in normalized):
            raise ValueError("Unsupported allergen")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Allergens must be unique")
        return normalized


class EvalTokenRequest(ProfileFields):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=32)
    city: City
    budget: Budget


class SignupProfile(EvalTokenRequest):
    display_name: str = Field(min_length=1, max_length=120)
    address: str = Field(min_length=1, max_length=500)
    latitude: Latitude
    longitude: Longitude
    allergens: list[str] = Field(max_length=32)


class ProfileUpdate(ProfileFields):
    display_name: str | None = Field(None, min_length=1, max_length=120)
    address: str | None = Field(None, min_length=1, max_length=500)
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    city: City | None = None
    diet: Diet | None = None
    budget: Budget | None = None
    allergens: list[str] | None = Field(None, max_length=32)

    @model_validator(mode="before")
    @classmethod
    def require_changes(cls, data):
        if isinstance(data, dict) and (not data or None in data.values()):
            raise ValueError("Supply at least one change and omit unchanged fields")
        return data


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=256)


class SignupRequest(LoginRequest):
    password: SecretStr = Field(min_length=8, max_length=256)
    profile: SignupProfile


class EvalTokenResponse(BaseModel):
    token: str


class SessionResponse(EvalTokenResponse):
    expires_at: datetime


class ProfileResponse(BaseModel):
    user_id: UUID
    display_name: str | None
    city: str
    address: str | None
    latitude: float | None
    longitude: float | None
    diet: str
    allergens: list[str]
    default_budget_paise: int
    profile_version: int

