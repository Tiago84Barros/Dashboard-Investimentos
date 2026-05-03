from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator


class TransactionCreate(BaseModel):
    account_id: int
    asset_id: int
    type: Literal["buy", "sell", "transfer_in", "transfer_out"]
    quantity: float
    price: float
    total: float
    currency: str = "BRL"
    date: datetime
    external_id: str

    @field_validator("quantity", "price", "total")
    @classmethod
    def must_be_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("deve ser maior que zero")
        return v


class TransactionOut(BaseModel):
    id: int
    account_id: int
    asset_id: int
    type: str
    quantity: float
    price: float
    total: float
    currency: str
    date: datetime
    external_id: str
    created_at: datetime

    model_config = {"from_attributes": True}
