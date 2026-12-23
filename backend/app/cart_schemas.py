from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.catalogue import Restaurant
from app.schemas import Budget, Diet, ProfileFields

DishId = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
Quantity = Annotated[int, Field(strict=True, ge=1, le=99)]
Version = Annotated[int, Field(ge=0, le=1_000_000_000)]
Spice = Annotated[int, Field(strict=True, ge=0, le=5)]


class Constraints(ProfileFields):
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list, max_length=32)
    budget: Budget | None = None
    max_eta_minutes: int | None = Field(None, strict=True, ge=1, le=1440)
    min_spice: Spice | None = None
    max_spice: Spice | None = None

    @model_validator(mode="before")
    @classmethod
    def validate_values(cls, values):
        if isinstance(values, dict):
            if None in values.values():
                raise ValueError("Omit unused constraints")
            if "budget" in values and type(values["budget"]) not in (int, float):
                raise ValueError("Budget must be a number in rupees")
        return values


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: DishId
    operation: Literal["add", "set", "remove", "replace"] = "add"
    quantity: Quantity | None = None
    replace_dish_id: DishId | None = None
    expected_version: Version | None = Field(None, strict=True)
    constraints: Constraints = Field(default_factory=Constraints)

    @model_validator(mode="after")
    def validate_operation(self):
        if any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Omit unused fields")
        if (self.operation == "replace") != (self.replace_dish_id is not None):
            raise ValueError("Only replace requires replace_dish_id")
        if self.operation == "remove" and self.quantity is not None:
            raise ValueError("Remove does not accept quantity")
        if self.operation == "set" and self.quantity is None:
            raise ValueError("Set requires quantity")
        return self


class SetQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: Quantity


class Line(BaseModel):
    dish_id: DishId
    name: str
    quantity: Quantity
    unit_price_paise: int
    line_total_paise: int


class Cart(BaseModel):
    cart_version: int
    items: list[Line]
    subtotal_paise: int
    fees_paise: int = 0
    tax_paise: int = 0
    total_paise: int
    currency: Literal["INR"] = "INR"
    constraints: dict
    restaurant: Restaurant | None = None
