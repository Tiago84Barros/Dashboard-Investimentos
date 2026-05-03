from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.schemas.portfolio import PortfolioPosition
from app.services.portfolio_service import build_portfolio_positions

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("", response_model=list[PortfolioPosition])
def get_portfolio(db: Session = Depends(get_db)) -> list[dict]:
    return build_portfolio_positions(db)
