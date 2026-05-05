from pydantic import BaseModel


class PortfolioPosition(BaseModel):
    ticker: str
    asset_name: str
    asset_type: str
    sector: str = "Outros"
    currency: str
    country: str
    quantity: float
    avg_price: float
    gross_cost: float
