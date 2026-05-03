from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator


class IncomeCreate(BaseModel):
    account_id: int
    asset_id: int
    amount: float
    currency: str = "BRL"
    date: datetime
    type: Literal["dividend", "jcp", "rendimento", "amortizacao", "other"]

    @field_validator("amount")
    @classmethod
    def must_be_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("deve ser maior que zero")
        return v


class IncomeOut(BaseModel):
    id: int
    account_id: int
    asset_id: int
    amount: float
    currency: str
    date: datetime
    type: str
    created_at: datetime

    model_config = {"from_attributes": True}
