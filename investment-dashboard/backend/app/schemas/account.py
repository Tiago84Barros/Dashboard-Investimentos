from datetime import datetime

from pydantic import BaseModel


class AccountCreate(BaseModel):
    institution_id: int
    name: str
    type: str
    currency: str = "BRL"


class AccountOut(BaseModel):
    id: int
    institution_id: int
    name: str
    type: str
    currency: str
    created_at: datetime

    model_config = {"from_attributes": True}
