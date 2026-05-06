"""
Serviço de carteira — duas estratégias:

1. SNAPSHOT (preferencial)
   Se existirem registros em xp_positions, usa o snapshot mais recente
   para quantidades/valores. O custo médio é calculado a partir das
   transações da B3 (quando disponíveis) para manter o YoC correto.

2. TRANSAÇÕES (fallback)
   Reconstrói posições a partir do histórico de compras/vendas da B3.
   Usado enquanto nenhum relatório XP foi importado.
"""
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from app.db.models.transaction import Transaction
from app.db.models.xp_position import XPPosition
from app.services.sector_data import get_sector
from app.api.v1.endpoints.exclusions import _load as _load_exclusions

# ── Constantes ────────────────────────────────────────────────────────────────

_BUY_TYPES   = {"buy"}
_SELL_TYPES  = {"sell"}
_SPLIT_TYPES = {"split"}

_MIN_POSITION_VALUE = Decimal("50.00")

# Prioridade dentro do mesmo dia: buys/splits ANTES de sells
_TYPE_PRIORITY = {"buy": 0, "split": 0, "transfer_in": 1, "transfer_out": 1, "sell": 2}

# Renomeações corporativas de ticker (ticker antigo → ticker novo)
_TICKER_RENAMES: dict[str, str] = {
    "MRFG3": "MBRF3",  # Marfrig → Marfrig Global Foods
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _base_ticker(ticker: str) -> str:
    """Remove sufixo F (fracionário) para consolidar com o lote principal."""
    t = ticker.upper().strip()
    if t.endswith("11F"):
        return t[:-1]
    if t.endswith("F") and len(t) > 4:
        return t[:-1]
    return t


def _costs_from_transactions(db: Session) -> dict[str, Decimal]:
    """
    Calcula custo total (gross_cost) por ticker-base a partir das transações B3.
    Retorna {ticker_base: gross_cost}.
    """
    transactions = (
        db.query(Transaction)
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .all()
    )
    transactions = sorted(
        transactions,
        key=lambda t: (t.date, _TYPE_PRIORITY.get(t.type, 1), t.id),
    )

    raw: dict[int, dict] = defaultdict(
        lambda: {"ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0")}
    )

    for tx in transactions:
        bucket = raw[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        qty   = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total    or 0))

        if tx.type in _BUY_TYPES:
            bucket["quantity"]   += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg      = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"]   < 0: bucket["quantity"]   = Decimal("0")
            if bucket["gross_cost"] < 0: bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    result: dict[str, Decimal] = {}
    for item in raw.values():
        if item["quantity"] > Decimal("0.001") and item["gross_cost"] > 0:
            base = _base_ticker(item["ticker"])
            base = _TICKER_RENAMES.get(base, base)
            result[base] = result.get(base, Decimal("0")) + item["gross_cost"]

    return result


# ── Estratégia 1: Snapshot XP ─────────────────────────────────────────────────

def _build_from_xp_snapshot(db: Session, report_date) -> list[dict]:
    positions = (
        db.query(XPPosition)
        .filter(XPPosition.report_date == report_date)
        .all()
    )

    # Consolida por ticker-base (Ações + Empréstimos do mesmo papel)
    by_ticker: dict[str, dict] = {}
    for pos in positions:
        base   = _base_ticker(pos.ticker)
        base   = _TICKER_RENAMES.get(base, base)
        qty    = Decimal(str(pos.quantity      or 0))
        mval   = Decimal(str(pos.market_value  or 0))
        invval = Decimal(str(pos.invested_value or 0))

        if base not in by_ticker:
            by_ticker[base] = {
                "ticker":        base,
                "asset_name":    pos.asset_name or base,
                "asset_type":    pos.asset_type or "stock",
                "currency":      pos.currency   or "BRL",
                "country":       pos.country    or "BR",
                "quantity":      qty,
                "market_value":  mval,
                "invested_value": invval,
            }
        else:
            by_ticker[base]["quantity"]       += qty
            by_ticker[base]["market_value"]   += mval
            by_ticker[base]["invested_value"] += invval
            # Mantém nome do ticker sem F
            if not pos.ticker.upper().endswith("F"):
                by_ticker[base]["asset_name"] = pos.asset_name or base
                by_ticker[base]["asset_type"] = pos.asset_type or "stock"

    # Custo a partir das transações B3
    cost_map = _costs_from_transactions(db)

    excluded = set(_load_exclusions())
    result   = []

    for base, item in by_ticker.items():
        if base in excluded:
            continue

        quantity = item["quantity"]
        if quantity <= Decimal("0"):
            continue

        # Custo: transações B3 > invested_value (Tesouro/RF) > market_value
        if base in cost_map and cost_map[base] > 0:
            gross_cost = cost_map[base]
        elif item["invested_value"] > 0:
            gross_cost = item["invested_value"]
        else:
            gross_cost = item["market_value"]

        if gross_cost < _MIN_POSITION_VALUE:
            continue

        avg_price = gross_cost / quantity if quantity > 0 else Decimal("0")
        sector    = get_sector(base, item["asset_type"])

        result.append({
            "ticker":       base,
            "asset_name":   item["asset_name"],
            "asset_type":   item["asset_type"],
            "sector":       sector,
            "currency":     item["currency"],
            "country":      item["country"],
            "quantity":     float(round(quantity,               2)),
            "avg_price":    float(round(avg_price,              4)),
            "gross_cost":   float(round(gross_cost,             2)),
            "market_value": float(round(item["market_value"],   2)),
        })

    result.sort(key=lambda x: -x["gross_cost"])
    return result


# ── Estratégia 2: apenas transações B3 (fallback) ────────────────────────────

def _build_from_transactions(db: Session) -> list[dict]:
    transactions = (
        db.query(Transaction)
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .all()
    )
    transactions = sorted(
        transactions,
        key=lambda t: (t.date, _TYPE_PRIORITY.get(t.type, 1), t.id),
    )

    raw: dict[int, dict] = defaultdict(
        lambda: {
            "ticker": "", "asset_name": "", "asset_type": "",
            "currency": "", "country": "",
            "quantity": Decimal("0"), "gross_cost": Decimal("0"),
        }
    )

    for tx in transactions:
        bucket = raw[tx.asset_id]
        bucket["ticker"]     = tx.asset.ticker
        bucket["asset_name"] = tx.asset.name
        bucket["asset_type"] = tx.asset.type
        bucket["currency"]   = tx.asset.currency
        bucket["country"]    = tx.asset.country

        qty   = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total    or 0))

        if tx.type in _BUY_TYPES:
            bucket["quantity"]   += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg      = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"]   < 0: bucket["quantity"]   = Decimal("0")
            if bucket["gross_cost"] < 0: bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    # Consolida fracionários (BBAS3F → BBAS3)
    consolidated: dict[str, dict] = {}
    for item in raw.values():
        if item["quantity"] <= Decimal("0.001"):
            continue
        if item["gross_cost"] < _MIN_POSITION_VALUE:
            continue
        base = _base_ticker(item["ticker"])
        base = _TICKER_RENAMES.get(base, base)
        if base not in consolidated:
            consolidated[base] = {**item, "ticker": base}
        else:
            consolidated[base]["quantity"]   += item["quantity"]
            consolidated[base]["gross_cost"] += item["gross_cost"]
            if not item["ticker"].endswith("F"):
                consolidated[base]["asset_name"] = item["asset_name"]
                consolidated[base]["asset_type"] = item["asset_type"]

    excluded = set(_load_exclusions())
    result   = []

    for base, item in consolidated.items():
        if base in excluded:
            continue
        quantity   = item["quantity"]
        gross_cost = item["gross_cost"]
        avg_price  = gross_cost / quantity if quantity > 0 else Decimal("0")
        sector     = get_sector(base, item["asset_type"])

        result.append({
            "ticker":     base,
            "asset_name": item["asset_name"],
            "asset_type": item["asset_type"],
            "sector":     sector,
            "currency":   item["currency"],
            "country":    item["country"],
            "quantity":     float(round(quantity,   2)),
            "avg_price":    float(round(avg_price,  4)),
            "gross_cost":   float(round(gross_cost, 2)),
            "market_value": 0.0,  # não disponível via transações
        })

    result.sort(key=lambda x: -x["gross_cost"])
    return result


# ── Ponto de entrada público ──────────────────────────────────────────────────

def build_portfolio_positions(db: Session) -> list[dict]:
    """
    Retorna posições ativas.
    Usa snapshot XP se disponível; caso contrário reconstrói via transações B3.
    """
    latest_date = db.query(sqlfunc.max(XPPosition.report_date)).scalar()
    if latest_date:
        return _build_from_xp_snapshot(db, latest_date)
    return _build_from_transactions(db)
