from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.cart_schemas import Cart
from app.catalogue import Restaurant

Code = Annotated[str, Field(min_length=1, max_length=256)]
Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="after")
    def reject_null(self):
        if any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Omit unused fields")
        return self


class PreviewRequest(RequestBody):
    approved_total_paise: int | None = Field(None, ge=0, le=1_000_000_000)


class PlaceRequest(RequestBody):
    confirmation_id: Code
    challenge_id: Code | None = None
    idempotency_key: Code | None = None


class CancelRequest(RequestBody):
    reason: Code | None = None


class Preview(Cart):
    restaurant: Restaurant
    delivery_address: Code
    eta_minutes: int
    confirmation_id: Code
    expires_at: datetime
    requires_high_value_ack: bool


class Receipt(BaseModel):
    order_id: UUID
    status: Status
    total_paise: int


class Event(BaseModel):
    status: Status
    at: datetime


class Tracking(Receipt):
    timeline: list[Event]
    next_update_at: datetime | None = None


class Cancellation(BaseModel):
    order_id: UUID
    status: Literal["CANCELLED"] = "CANCELLED"
