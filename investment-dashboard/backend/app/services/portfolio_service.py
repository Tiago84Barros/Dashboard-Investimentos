"""
Serviço de carteira — visão global Brasil + internacional.

1. SNAPSHOT XP, preferencial para a carteira nacional.
2. TRANSAÇÕES, fallback quando não há snapshot XP.
3. NOMAD, sempre incorporada ao resultado final quando houver transações nomad-*.

A carteira internacional da Nomad é convertida para BRL na camada de portfólio para
que Dashboard, Carteira, Análise de Risco, Distribuição e demais visões trabalhem
com um único portfólio global em reais.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

import requests
from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from app.db.models.transaction import Transaction
from app.db.models.xp_position import XPPosition
from app.services.sector_data import get_sector
from app.api.v1.endpoints.exclusions import _load as _load_exclusions
from app.api.v1.endpoints.position_overrides import _load as _load_overrides

_BUY_TYPES = {"buy"}
_SELL_TYPES = {"sell"}
_SPLIT_TYPES = {"split"}

_MIN_POSITION_VALUE = Decimal("50.00")
_TYPE_PRIORITY = {"buy": 0, "split": 0, "transfer_in": 1, "transfer_out": 1, "sell": 2}
_TICKER_RENAMES: dict[str, str] = {"MRFG3": "MBRF3"}

_USD_BRL_FALLBACK = Decimal("5.70")
_US_ETF_NAMES: dict[str, str] = {
    "SPY": "SPDR S&P 500 ETF Trust",
    "IEFA": "iShares Core MSCI EAFE ETF",
    "SGOV": "iShares 0-3 Month Treasury Bond ETF",
    "TFLO": "iShares Treasury Floating Rate Bond ETF",
    "QQQ": "Invesco QQQ Trust",
    "VTI": "Vanguard Total Stock Market ETF",
    "VEA": "Vanguard FTSE Developed Markets ETF",
    "BND": "Vanguard Total Bond Market ETF",
    "AGG": "iShares Core U.S. Aggregate Bond ETF",
    "IVV": "iShares Core S&P 500 ETF",
    "VOO": "Vanguard S&P 500 ETF",
}


def _base_ticker(ticker: str) -> str:
    t = ticker.upper().strip()
    if t.endswith("11F"):
        return t[:-1]
    if t.endswith("F") and len(t) > 4:
        return t[:-1]
    return t


def _current_usd_brl() -> Decimal:
    try:
        import yfinance as yf
        df = yf.download("USDBRL=X", period="5d", interval="1d", auto_adjust=True, progress=False)
        if not df.empty:
            close = df["Close"]
            if hasattr(close, "dropna"):
                return Decimal(str(float(close.dropna().iloc[-1])))
    except Exception:
        pass
    return _USD_BRL_FALLBACK


def _current_us_prices(tickers: list[str]) -> dict[str, Decimal]:
    if not tickers:
        return {}
    try:
        import yfinance as yf
        df = yf.download(" ".join(tickers), period="5d", interval="1d", auto_adjust=True, progress=False)
        if df.empty:
            return {}
        is_multi = hasattr(df.columns, "nlevels") and df.columns.nlevels > 1
        result: dict[str, Decimal] = {}
        for ticker in tickers:
            try:
                close = df["Close"][ticker] if is_multi else df["Close"]
                close = close.dropna()
                if len(close):
                    result[ticker] = Decimal(str(float(close.iloc[-1])))
            except Exception:
                continue
        return result
    except Exception:
        return {}


def _costs_from_transactions(db: Session) -> dict[str, Decimal]:
    """Calcula custo total por ticker-base a partir das transações nacionais em BRL.
    Reinicia o custo quando a posição é totalmente vendida (venda completa → zero)
    ou quando há um override manual de data de início de posição.
    """
    from datetime import datetime, timezone

    transactions = db.query(Transaction).order_by(Transaction.date.asc(), Transaction.id.asc()).all()
    transactions = sorted(transactions, key=lambda t: (t.date, _TYPE_PRIORITY.get(t.type, 1), t.id))

    # Overrides manuais: {TICKER_BASE: datetime}
    raw_overrides = _load_overrides()
    override_dates: dict[str, object] = {}
    for ticker, ds in raw_overrides.items():
        try:
            d = datetime.fromisoformat(ds)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            override_dates[ticker] = d
        except Exception:
            pass

    raw: dict[int, dict] = defaultdict(lambda: {
        "ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0"),
    })

    for tx in transactions:
        if str(tx.external_id or "").startswith("nomad-"):
            continue
        bucket = raw[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        qty = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total or 0))

        base = _TICKER_RENAMES.get(_base_ticker(tx.asset.ticker), _base_ticker(tx.asset.ticker))
        cutoff = override_dates.get(base)

        # Se existe override e esta transação é anterior ao corte, zera o bucket
        # para que apenas as transações a partir do corte sejam consideradas
        if cutoff is not None:
            tx_date = tx.date
            if hasattr(tx_date, "tzinfo") and tx_date.tzinfo is None:
                tx_date = tx_date.replace(tzinfo=timezone.utc)
            if tx_date < cutoff:
                # Transação anterior ao override → reseta acumulador e pula
                bucket["quantity"] = Decimal("0")
                bucket["gross_cost"] = Decimal("0")
                continue

        if tx.type in _BUY_TYPES:
            # Se posição estava zerada, reinicia (ciclo novo após venda total)
            if bucket["quantity"] <= Decimal("0.001"):
                bucket["quantity"] = Decimal("0")
                bucket["gross_cost"] = Decimal("0")
            bucket["quantity"] += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"] < 0:
                bucket["quantity"] = Decimal("0")
            if bucket["gross_cost"] < 0:
                bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    result: dict[str, Decimal] = {}
    for item in raw.values():
        if item["quantity"] > Decimal("0.001") and item["gross_cost"] > 0:
            base = _base_ticker(item["ticker"])
            base = _TICKER_RENAMES.get(base, base)
            result[base] = result.get(base, Decimal("0")) + item["gross_cost"]
    return result


def position_inception_dates(db: Session) -> dict[int, object]:
    """Retorna, por asset_id, a data da primeira compra após a última venda total.

    Quando um ativo é vendido completamente e depois recomprado, apenas o histórico
    a partir da recompra é relevante (preço médio, dividendos, etc.).
    Ativos nunca vendidos na totalidade retornam None (sem corte de data).
    """
    transactions = db.query(Transaction).order_by(Transaction.date.asc(), Transaction.id.asc()).all()
    transactions = sorted(transactions, key=lambda t: (t.date, _TYPE_PRIORITY.get(t.type, 1), t.id))

    # asset_id → {"quantity", "inception_date", "zeroed"}
    state: dict[int, dict] = defaultdict(lambda: {
        "quantity": Decimal("0"), "inception_date": None, "zeroed": False,
    })

    for tx in transactions:
        if str(tx.external_id or "").startswith("nomad-"):
            continue
        s = state[tx.asset_id]
        qty = Decimal(str(tx.quantity or 0))

        if tx.type in _BUY_TYPES:
            # Posição estava zerada → esta compra é o início do novo ciclo
            if s["quantity"] <= Decimal("0.001"):
                if s["zeroed"]:
                    s["inception_date"] = tx.date
                s["quantity"] = Decimal("0")
            s["quantity"] += qty
        elif tx.type in _SELL_TYPES:
            s["quantity"] -= qty
            if s["quantity"] < 0:
                s["quantity"] = Decimal("0")
            if s["quantity"] <= Decimal("0.001"):
                s["quantity"] = Decimal("0")
                s["zeroed"] = True   # marcado: houve venda total
        elif tx.type in _SPLIT_TYPES:
            s["quantity"] += qty

    auto_result = {asset_id: s["inception_date"] for asset_id, s in state.items()}

    # Aplica overrides manuais: ticker → data (substitui o cálculo automático)
    overrides = _load_overrides()  # {TICKER: "YYYY-MM-DD"}
    if overrides:
        from datetime import datetime, timezone
        # Constrói mapa asset_id → ticker a partir das transações já lidas
        id_to_ticker: dict[int, str] = {}
        for tx in transactions:
            id_to_ticker[tx.asset_id] = _base_ticker(tx.asset.ticker)

        for asset_id, ticker in id_to_ticker.items():
            ticker_base = _TICKER_RENAMES.get(ticker, ticker)
            if ticker_base in overrides:
                try:
                    d = datetime.fromisoformat(overrides[ticker_base])
                    if d.tzinfo is None:
                        d = d.replace(tzinfo=timezone.utc)
                    auto_result[asset_id] = d
                except Exception:
                    pass

    return auto_result


def _build_from_xp_snapshot(db: Session, report_date) -> list[dict]:
    positions = db.query(XPPosition).filter(XPPosition.report_date == report_date).all()
    by_ticker: dict[str, dict] = {}

    for pos in positions:
        base = _TICKER_RENAMES.get(_base_ticker(pos.ticker), _base_ticker(pos.ticker))
        qty = Decimal(str(pos.quantity or 0))
        mval = Decimal(str(pos.market_value or 0))
        invval = Decimal(str(pos.invested_value or 0))

        if base not in by_ticker:
            by_ticker[base] = {
                "ticker": base,
                "asset_name": pos.asset_name or base,
                "asset_type": pos.asset_type or "stock",
                "currency": pos.currency or "BRL",
                "country": pos.country or "BR",
                "quantity": qty,
                "market_value": mval,
                "invested_value": invval,
            }
        else:
            by_ticker[base]["quantity"] += qty
            by_ticker[base]["market_value"] += mval
            by_ticker[base]["invested_value"] += invval
            if not pos.ticker.upper().endswith("F"):
                by_ticker[base]["asset_name"] = pos.asset_name or base
                by_ticker[base]["asset_type"] = pos.asset_type or "stock"

    cost_map = _costs_from_transactions(db)
    excluded = set(_load_exclusions())
    result = []

    for base, item in by_ticker.items():
        if base in excluded:
            continue
        quantity = item["quantity"]
        if quantity <= Decimal("0"):
            continue

        if base in cost_map and cost_map[base] > 0:
            gross_cost = cost_map[base]
        elif item["invested_value"] > 0:
            gross_cost = item["invested_value"]
        else:
            gross_cost = item["market_value"]

        if gross_cost < _MIN_POSITION_VALUE:
            continue

        avg_price = gross_cost / quantity if quantity > 0 else Decimal("0")
        sector = get_sector(base, item["asset_type"])

        result.append({
            "ticker": base,
            "asset_name": item["asset_name"],
            "asset_type": item["asset_type"],
            "sector": sector,
            "currency": "BRL",
            "country": item["country"],
            "quantity": float(round(quantity, 2)),
            "avg_price": float(round(avg_price, 4)),
            "gross_cost": float(round(gross_cost, 2)),
            "market_value": float(round(item["market_value"], 2)),
        })

    result.sort(key=lambda x: -x["gross_cost"])
    return result


def _build_from_transactions(db: Session) -> list[dict]:
    transactions = db.query(Transaction).order_by(Transaction.date.asc(), Transaction.id.asc()).all()
    transactions = sorted(transactions, key=lambda t: (t.date, _TYPE_PRIORITY.get(t.type, 1), t.id))

    raw: dict[int, dict] = defaultdict(lambda: {
        "ticker": "", "asset_name": "", "asset_type": "", "currency": "", "country": "",
        "quantity": Decimal("0"), "gross_cost": Decimal("0"),
    })

    for tx in transactions:
        if str(tx.external_id or "").startswith("nomad-"):
            continue
        bucket = raw[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        bucket["asset_name"] = tx.asset.name
        bucket["asset_type"] = tx.asset.type
        bucket["currency"] = tx.asset.currency
        bucket["country"] = tx.asset.country
        qty = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total or 0))

        if tx.type in _BUY_TYPES:
            # Se posição estava zerada, reinicia o ciclo de custo (venda total → recompra)
            if bucket["quantity"] <= Decimal("0.001"):
                bucket["quantity"] = Decimal("0")
                bucket["gross_cost"] = Decimal("0")
            bucket["quantity"] += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"] < 0:
                bucket["quantity"] = Decimal("0")
            if bucket["gross_cost"] < 0:
                bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    consolidated: dict[str, dict] = {}
    for item in raw.values():
        if item["quantity"] <= Decimal("0.001") or item["gross_cost"] < _MIN_POSITION_VALUE:
            continue
        base = _TICKER_RENAMES.get(_base_ticker(item["ticker"]), _base_ticker(item["ticker"]))
        if base not in consolidated:
            consolidated[base] = {**item, "ticker": base}
        else:
            consolidated[base]["quantity"] += item["quantity"]
            consolidated[base]["gross_cost"] += item["gross_cost"]
            if not item["ticker"].endswith("F"):
                consolidated[base]["asset_name"] = item["asset_name"]
                consolidated[base]["asset_type"] = item["asset_type"]

    excluded = set(_load_exclusions())
    result = []

    for base, item in consolidated.items():
        if base in excluded:
            continue
        quantity = item["quantity"]
        gross_cost = item["gross_cost"]
        avg_price = gross_cost / quantity if quantity > 0 else Decimal("0")
        sector = get_sector(base, item["asset_type"])
        result.append({
            "ticker": base,
            "asset_name": item["asset_name"],
            "asset_type": item["asset_type"],
            "sector": sector,
            "currency": "BRL",
            "country": item["country"],
            "quantity": float(round(quantity, 2)),
            "avg_price": float(round(avg_price, 4)),
            "gross_cost": float(round(gross_cost, 2)),
            "market_value": 0.0,
        })

    result.sort(key=lambda x: -x["gross_cost"])
    return result


def _build_nomad_positions(db: Session) -> list[dict]:
    """Consolida transações Nomad em USD e devolve posições convertidas para BRL."""
    txs = (
        db.query(Transaction)
        .filter(Transaction.external_id.like("nomad-%"))
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .all()
    )
    if not txs:
        return []

    raw: dict[str, dict] = defaultdict(lambda: {
        "ticker": "", "asset_name": "", "asset_type": "etf", "quantity": Decimal("0"), "gross_cost_usd": Decimal("0"),
    })

    for tx in txs:
        ticker = (tx.asset.ticker or "").upper().strip()
        if not ticker:
            continue
        bucket = raw[ticker]
        bucket["ticker"] = ticker
        bucket["asset_name"] = tx.asset.name or _US_ETF_NAMES.get(ticker, ticker)
        bucket["asset_type"] = tx.asset.type or "etf"
        qty = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total or 0))
        if tx.type in _BUY_TYPES:
            bucket["quantity"] += qty
            bucket["gross_cost_usd"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg = bucket["gross_cost_usd"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost_usd"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"] < 0:
                bucket["quantity"] = Decimal("0")
            if bucket["gross_cost_usd"] < 0:
                bucket["gross_cost_usd"] = Decimal("0")

    usd_brl = _current_usd_brl()
    current_prices = _current_us_prices(list(raw.keys()))
    result = []
    excluded = set(_load_exclusions())

    for ticker, item in raw.items():
        if ticker in excluded:
            continue
        quantity = item["quantity"]
        gross_cost_usd = item["gross_cost_usd"]
        if quantity <= Decimal("0.000001") or gross_cost_usd <= 0:
            continue
        gross_cost_brl = gross_cost_usd * usd_brl
        avg_price_brl = gross_cost_brl / quantity if quantity > 0 else Decimal("0")
        price_usd = current_prices.get(ticker)
        market_value_brl = (price_usd * quantity * usd_brl) if price_usd else gross_cost_brl

        result.append({
            "ticker": ticker,
            "asset_name": item["asset_name"],
            "asset_type": item["asset_type"] or "etf",
            "sector": "ETF - Internacional",
            "currency": "BRL",
            "country": "US",
            "quantity": float(round(quantity, 6)),
            "avg_price": float(round(avg_price_brl, 4)),
            "gross_cost": float(round(gross_cost_brl, 2)),
            "market_value": float(round(market_value_brl, 2)),
            "source": "nomad",
            "original_currency": "USD",
            "gross_cost_usd": float(round(gross_cost_usd, 2)),
            "fx_rate": float(round(usd_brl, 4)),
        })

    result.sort(key=lambda x: -x["gross_cost"])
    return result


def build_portfolio_positions(db: Session) -> list[dict]:
    """Retorna posições ativas globais: Brasil + Nomad internacional convertida para BRL."""
    latest_date = db.query(sqlfunc.max(XPPosition.report_date)).scalar()
    if latest_date:
        base = _build_from_xp_snapshot(db, latest_date)
    else:
        base = _build_from_transactions(db)
    nomad = _build_nomad_positions(db)
    merged = [*base, *nomad]
    merged.sort(key=lambda x: -float(x.get("gross_cost") or 0))
    return merged
