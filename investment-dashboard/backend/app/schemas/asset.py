from datetime import datetime

from pydantic import BaseModel


class AssetCreate(BaseModel):
    ticker: str
    name: str
    type: str
    currency: str = "BRL"
    country: str = "BR"


class AssetOut(BaseModel):
    id: int
    ticker: str
    name: str
    type: str
    currency: str
    country: str
    created_at: datetime

    model_config = {"from_attributes": True}
