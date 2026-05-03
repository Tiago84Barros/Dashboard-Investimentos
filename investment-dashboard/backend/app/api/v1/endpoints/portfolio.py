from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services.portfolio_service import build_portfolio_positions

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("")
def get_portfolio() -> list[dict]:
    db: Session = SessionLocal()
    try:
        return build_portfolio_positions(db)
    finally:
        db.close()