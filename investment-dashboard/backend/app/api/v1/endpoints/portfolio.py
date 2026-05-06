from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.db.models.xp_position import XPPosition
from app.schemas.portfolio import PortfolioPosition
from app.services.portfolio_service import build_portfolio_positions

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("", response_model=list[PortfolioPosition])
def get_portfolio(db: Session = Depends(get_db)) -> list[dict]:
    return build_portfolio_positions(db)


@router.get("/snapshots")
def get_snapshots(db: Session = Depends(get_db)) -> list[dict]:
    """
    Retorna evolução patrimonial por data de relatório XP.
    Agrega invested_value e market_value por report_date e asset_type.
    """
    rows = (
        db.query(
            XPPosition.report_date,
            XPPosition.asset_type,
            func.sum(XPPosition.invested_value).label("invested"),
            func.sum(XPPosition.market_value).label("market"),
        )
        .group_by(XPPosition.report_date, XPPosition.asset_type)
        .order_by(XPPosition.report_date)
        .all()
    )

    # Agrupa em dicionário por data
    from collections import defaultdict
    by_date: dict[str, dict] = defaultdict(lambda: {
        "report_date": "",
        "total_invested": 0.0,
        "total_market": 0.0,
        "by_type": {},
    })

    for report_date, asset_type, invested, market in rows:
        key = str(report_date)
        by_date[key]["report_date"] = key
        inv = float(invested or 0)
        mkt = float(market or 0)
        by_date[key]["total_invested"] += inv
        by_date[key]["total_market"]   += mkt
        by_date[key]["by_type"][asset_type] = {
            "invested": inv,
            "market":   mkt,
        }

    return sorted(by_date.values(), key=lambda x: x["report_date"])
