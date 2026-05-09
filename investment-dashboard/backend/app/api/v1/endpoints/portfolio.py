from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.db.models.xp_position import XPPosition
from app.schemas.portfolio import PortfolioPosition
from app.services.portfolio_service import build_portfolio_positions
from app.services.price_service import TRADEABLE_TYPES, fetch_b3_prices

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("", response_model=list[PortfolioPosition])
def get_portfolio(db: Session = Depends(get_db)) -> list[dict]:
    return build_portfolio_positions(db)


@router.get("/snapshots")
def get_snapshots(db: Session = Depends(get_db)) -> list[dict]:
    """
    Retorna evolução patrimonial por data.

    - Histórico base: snapshots XP por report_date.
    - Linha atual: portfólio global calculado em /portfolio, já incluindo Nomad
      convertida para BRL.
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
        by_date[key]["total_market"] += mkt
        by_date[key]["by_type"][asset_type] = {
            "invested": inv,
            "market": mkt,
        }

    # Snapshot atual global: Brasil + internacional/Nomad convertida para BRL.
    current_positions = build_portfolio_positions(db)
    if current_positions:
        today_key = date.today().isoformat()
        current = {
            "report_date": today_key,
            "total_invested": 0.0,
            "total_market": 0.0,
            "by_type": {},
        }
        for pos in current_positions:
            asset_type = pos.get("asset_type") or "outros"
            invested = float(pos.get("gross_cost") or 0)
            market = float(pos.get("market_value") or 0)
            if market <= 0:
                market = invested
            current["total_invested"] += invested
            current["total_market"] += market
            bucket = current["by_type"].setdefault(asset_type, {"invested": 0.0, "market": 0.0})
            bucket["invested"] += invested
            bucket["market"] += market
        by_date[today_key] = current

    return sorted(by_date.values(), key=lambda x: x["report_date"])


@router.get("/live-prices")
def get_live_prices(db: Session = Depends(get_db)) -> dict:
    """
    Retorna cotações em tempo real do Yahoo Finance para todos os ativos
    negociáveis (stock / fii / etf) da carteira atual.

    A carteira atual já inclui ativos nacionais e internacionais. O serviço de
    preços atual usa B3; ativos Nomad já vêm com market_value atualizado pelo
    serviço de portfólio.
    """
    positions = build_portfolio_positions(db)
    tickers = [
        p["ticker"]
        for p in positions
        if p.get("asset_type") in TRADEABLE_TYPES and p.get("country") != "US"
    ]
    return fetch_b3_prices(tickers)
