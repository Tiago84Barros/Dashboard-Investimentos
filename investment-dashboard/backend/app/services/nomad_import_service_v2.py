"""Nomad PDF import service v2.

Supports Apex PDFs in English/Portuguese and comma-decimal values.
Transactions are stored in USD; BRL conversion remains in the dashboard.
"""
from __future__ import annotations

import hashlib
import io
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from sqlalchemy.orm import Session

from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.institution import Institution
from app.db.models.transaction import Transaction

ETF_TYPE = "etf"
NAME_MAP = {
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


def _to_float(value: Any) -> float:
    if value is None:
        return 0.0
    raw = str(value).strip()
    if not raw:
        return 0.0
    negative = raw.startswith("(") and raw.endswith(")")
    raw = raw.replace("US$", "").replace("R$", "").replace("$", "")
    raw = raw.replace("(", "").replace(")", "").replace(" ", "").strip()
    try:
        if "," in raw and "." in raw:
            if raw.rfind(",") > raw.rfind("."):
                raw = raw.replace(".", "").replace(",", ".")
            else:
                raw = raw.replace(",", "")
        elif "," in raw:
            raw = raw.replace(",", ".")
        number = float(raw)
        return -number if negative else number
    except Exception:
        return 0.0


def _make_ext_id(prefix: str, *parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return f"{prefix}-" + hashlib.md5(raw.encode()).hexdigest()[:16]


def _parse_apex_date(value: str) -> datetime:
    return datetime.strptime(value.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _parse_dw_date(value: str) -> datetime:
    return datetime.strptime(value.strip(), "%m/%d/%Y").replace(tzinfo=timezone.utc)


def _extract_text(pdf_bytes: bytes) -> str:
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError("pdfplumber não instalado. Adicione pdfplumber ao requirements.txt.")
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def _fetch_ptax(trade_date: datetime) -> float:
    for delta in range(6):
        d = trade_date - timedelta(days=delta)
        date_str = d.strftime("%m-%d-%Y")
        url = (
            "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
            f"CotacaoDolarDia(dataCotacao=@dataCotacao)?"
            f"@dataCotacao='{date_str}'&$format=json&$select=cotacaoCompra"
        )
        try:
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            values = r.json().get("value", [])
            if values:
                return float(values[-1]["cotacaoCompra"])
        except Exception:
            continue
    return 5.70


def _is_apex(text: str) -> bool:
    lower = text.lower()
    has_iso_pair = bool(re.search(r"\d{4}-\d{2}-\d{2}\s+\d{4}-\d{2}-\d{2}", text))
    has_row = bool(re.search(r"\d{4}-\d{2}-\d{2}\s+\d{4}-\d{2}-\d{2}\s+[A-Z]{2,10}\s+[-\d.,]+", text))
    has_action_or_header = any(
        marker in lower
        for marker in [
            "you bought",
            "you sold",
            "você comprou",
            "voce comprou",
            "você vendeu",
            "voce vendeu",
            "símbolo",
            "simbolo",
            "valor líquido",
            "valor liquido",
        ]
    )
    return has_iso_pair and (has_row or has_action_or_header)


def _is_drivewealth(text: str) -> bool:
    return "Principal Amount" in text and "DriveWealth" in text


def _parse_apex(text: str) -> list[dict]:
    lines = text.split("\n")
    trades: list[dict] = []
    num = r"-?[\d.,]+"
    row_re = re.compile(
        rf"(\d{{4}}-\d{{2}}-\d{{2}})\s+(\d{{4}}-\d{{2}}-\d{{2}})\s+"
        rf"([A-Z]{{1,10}})\s+({num})\s+({num})\s+"
        rf"({num})\s+({num})\s+({num})\s+({num})\s+({num})"
    )
    desc_re = re.compile(
        r"DESC:\s*(.+?)(?:\s+Trade#:\s*(\S+))?(?:\s+(?:CAP|TETO):|$)",
        flags=re.IGNORECASE,
    )
    action = "buy"
    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        lower = line.lower()
        if "you bought" in lower or "você comprou" in lower or "voce comprou" in lower:
            action = "buy"
        elif "you sold" in lower or "você vendeu" in lower or "voce vendeu" in lower:
            action = "sell"
        m = row_re.search(line)
        if not m:
            continue
        trade_date, _settle_date, symbol, qty_s, price_s, _gross_s, _comm_s, _fee_s, _add_s, net_s = m.groups()
        symbol = symbol.upper()
        name = NAME_MAP.get(symbol, symbol)
        trade_number = ""
        if i + 1 < len(lines):
            dm = desc_re.search(lines[i + 1])
            if dm:
                name = (dm.group(1) or name).strip()
                trade_number = dm.group(2) or ""
        quantity = abs(_to_float(qty_s))
        price = _to_float(price_s)
        net = abs(_to_float(net_s))
        if quantity <= 0 or price <= 0 or net <= 0:
            continue
        ext_raw = trade_number or f"{trade_date}|{symbol}|{qty_s}|{price_s}|{net_s}"
        trades.append({
            "symbol": symbol,
            "name": name,
            "action": action,
            "quantity": quantity,
            "price_usd": price,
            "net_usd": net,
            "trade_date": _parse_apex_date(trade_date),
            "ext_id": _make_ext_id("nomad-apex", ext_raw),
        })
    return trades


def _parse_drivewealth(text: str) -> list[dict]:
    lines = text.split("\n")
    trades: list[dict] = []
    num = r"-?[\d.,]+"
    row_re = re.compile(
        rf"^([A-Z]{{2,10}})\s+(.+?)\s+(?:M|C)\s+(Buy|Sell)\s+"
        rf"\d+:\d+:\d+\s+(?:AM|PM)\s+({num})\s+({num})\s+"
        r"(\d+/\d+/\d{4})\s+(\d+/\d+/\d{4})"
    )
    net_re = re.compile(r"Net Amount\s+(\(?\$?[\d.,]+\)?)")
    for i, raw_line in enumerate(lines):
        m = row_re.match(raw_line.strip())
        if not m:
            continue
        symbol, desc, action, qty_s, price_s, trade_date_s, _settle_date = m.groups()
        symbol = symbol.upper()
        quantity = abs(_to_float(qty_s))
        price = _to_float(price_s)
        net = quantity * price
        for line in lines[i + 1 : min(i + 9, len(lines))]:
            nm = net_re.search(line)
            if nm:
                net = abs(_to_float(nm.group(1)))
                break
        trades.append({
            "symbol": symbol,
            "name": NAME_MAP.get(symbol, desc.strip() or symbol),
            "action": action.lower(),
            "quantity": quantity,
            "price_usd": price,
            "net_usd": net,
            "trade_date": _parse_dw_date(trade_date_s),
            "ext_id": _make_ext_id("nomad-dw", trade_date_s, symbol, qty_s, price_s),
        })
    return trades


def _get_or_create_institution(db: Session) -> Institution:
    inst = db.query(Institution).filter_by(code="NOMAD").first()
    if not inst:
        inst = Institution(name="Nomad Investment Services Inc.", code="NOMAD", country="US", base_currency="USD")
        db.add(inst)
        db.flush()
    return inst


def _get_or_create_account(db: Session, institution: Institution) -> Account:
    account = db.query(Account).filter_by(name="Nomad - Carteira Internacional").first()
    if not account:
        account = Account(institution_id=institution.id, name="Nomad - Carteira Internacional", type="brokerage", currency="USD")
        db.add(account)
        db.flush()
    return account


def _get_or_create_asset(db: Session, symbol: str, name: str) -> Asset:
    asset = db.query(Asset).filter_by(ticker=symbol).first()
    if not asset:
        asset = Asset(ticker=symbol, name=name or NAME_MAP.get(symbol, symbol), type=ETF_TYPE, currency="USD", country="US")
        db.add(asset)
        db.flush()
    elif (not asset.name or asset.name == symbol) and name:
        asset.name = name
    return asset


def parse_nomad_pdf(file_bytes: bytes, filename: str, db: Session) -> dict:
    stats = {"transactions": 0, "duplicates": 0, "skipped": 0, "errors": [], "ptax_used": {}}
    try:
        text = _extract_text(file_bytes)
    except Exception as exc:
        stats["errors"].append(f"[{filename}] Erro ao ler PDF: {exc}")
        return stats
    if _is_apex(text):
        trades = _parse_apex(text)
        fmt = "Apex Clearing"
    elif _is_drivewealth(text):
        trades = _parse_drivewealth(text)
        fmt = "DriveWealth"
    else:
        snippet = " | ".join(text.split()[:40]) if text.strip() else "(texto vazio)"
        stats["errors"].append(f"[{filename}] Formato de PDF não reconhecido. Primeiras palavras extraídas: {snippet}")
        return stats
    if not trades:
        stats["errors"].append(f"[{filename}] ({fmt}) Nenhuma negociação encontrada.")
        return stats
    institution = _get_or_create_institution(db)
    account = _get_or_create_account(db, institution)
    ptax_cache: dict[str, float] = {}
    for trade in trades:
        try:
            if db.query(Transaction).filter_by(external_id=trade["ext_id"]).first():
                stats["duplicates"] += 1
                continue
            date_key = trade["trade_date"].strftime("%Y-%m-%d")
            if date_key not in ptax_cache:
                ptax_cache[date_key] = _fetch_ptax(trade["trade_date"])
            stats["ptax_used"][date_key] = ptax_cache[date_key]
            net_usd = round(float(trade["net_usd"]), 2)
            if net_usd == 0:
                stats["skipped"] += 1
                continue
            asset = _get_or_create_asset(db, trade["symbol"], trade["name"])
            try:
                sp = db.begin_nested()
                tx = Transaction(
                    account_id=account.id,
                    asset_id=asset.id,
                    type="buy" if trade["action"] == "buy" else "sell",
                    quantity=trade["quantity"],
                    price=trade["price_usd"],
                    total=net_usd,
                    currency="USD",
                    date=trade["trade_date"],
                    external_id=trade["ext_id"],
                )
                db.add(tx)
                db.flush()
                sp.commit()
                stats["transactions"] += 1
            except Exception as exc:
                sp.rollback()
                if "unique" in str(exc).lower() or "duplicate" in str(exc).lower():
                    stats["duplicates"] += 1
                else:
                    stats["errors"].append(f"[{filename}] {trade['symbol']}: {exc}")
        except Exception as exc:
            stats["errors"].append(f"[{filename}] Erro em {trade.get('symbol', '?')}: {exc}")
    db.commit()
    return stats


def list_nomad_transactions(db: Session) -> list[dict]:
    rows = (
        db.query(Transaction, Asset)
        .join(Asset, Asset.id == Transaction.asset_id)
        .filter(Transaction.external_id.like("nomad-%"))
        .order_by(Transaction.date.desc(), Asset.ticker.asc(), Transaction.id.desc())
        .all()
    )
    return [{
        "id": tx.id,
        "date": tx.date.isoformat() if tx.date else None,
        "ticker": asset.ticker,
        "asset_name": asset.name,
        "type": tx.type,
        "quantity": float(tx.quantity or 0),
        "price_usd": float(tx.price or 0),
        "total_usd": float(tx.total or 0),
        "currency": tx.currency,
        "external_id": tx.external_id,
    } for tx, asset in rows]


def summarize_nomad_positions(db: Session) -> list[dict]:
    positions: dict[str, dict] = {}
    for tx in list_nomad_transactions(db):
        ticker = tx["ticker"]
        pos = positions.setdefault(ticker, {
            "ticker": ticker,
            "asset_name": tx["asset_name"],
            "quantity": 0.0,
            "buys_usd": 0.0,
            "sells_usd": 0.0,
            "net_invested_usd": 0.0,
            "transactions": 0,
        })
        qty = float(tx["quantity"] or 0)
        total = float(tx["total_usd"] or 0)
        if tx["type"] == "buy":
            pos["quantity"] += qty
            pos["buys_usd"] += total
            pos["net_invested_usd"] += total
        elif tx["type"] == "sell":
            pos["quantity"] -= qty
            pos["sells_usd"] += total
            pos["net_invested_usd"] -= total
        pos["transactions"] += 1
    return sorted(positions.values(), key=lambda item: item["ticker"])


def delete_nomad_transactions(db: Session) -> dict:
    txs = db.query(Transaction).filter(Transaction.external_id.like("nomad-%")).all()
    deleted = len(txs)
    for tx in txs:
        db.delete(tx)
    db.commit()
    return {"deleted_transactions": deleted}
