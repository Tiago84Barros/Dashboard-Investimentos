from pydantic import BaseModel


class InstitutionOut(BaseModel):
    id: int
    name: str
    code: str
    country: str
    base_currency: str

    model_config = {"from_attributes": True}
