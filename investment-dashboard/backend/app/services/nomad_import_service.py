"""
Parser dos PDFs de confirmação de negociação da Nomad.

Suporta dois formatos emitidos pela Nomad:
  - Apex Clearing  (2026+) : "Trade Confirmation"  — tabela Trade Date/Symbol/Qty/Price
  - DriveWealth   (até 2025): "Transaction Confirmation" — layout diferente

Fluxo:
  1. Extrai texto via pdfplumber
  2. Detecta o formato
  3. Parseia as operações (Buy / Sell)
  4. Busca PTAX histórica no Banco Central (BCB PTAX API)
  5. Mantém valores importados em USD na Transaction
  6. Grava Asset (USD/US) + Transaction (price e total em USD)

Observação importante:
  O dashboard converte ativos internacionais para BRL na camada de exibição.
  Por isso, Transaction.price e Transaction.total devem permanecer na mesma moeda
  indicada por Transaction.currency. Para Nomad, essa moeda é USD.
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


# ── Constantes ────────────────────────────────────────────────────────────────

_ETF_TYPE = "etf"

# Setor/categoria por ticker — usado pelo sector_data via lookup externo
_SECTOR_MAP: dict[str, str] = {
    "SPY":  "ETF - US Equity",
    "IEFA": "ETF - International Equity",
    "SGOV": "ETF - US Fixed Income",
    "TFLO": "ETF - US Fixed Income",
    "QQQ":  "ETF - US Equity",
    "VTI":  "ETF - US Equity",
    "VEA":  "ETF - International Equity",
    "BND":  "ETF - US Fixed Income",
    "AGG":  "ETF - US Fixed Income",
    "IVV":  "ETF - US Equity",
    "VOO":  "ETF - US Equity",
    "GLD":  "ETF - Commodities",
    "SLV":  "ETF - Commodities",
}

# Nome completo por ticker (fallback quando o PDF não tem DESC)
_NAME_MAP: dict[str, str] = {
    "SPY":  "SPDR S&P 500 ETF Trust",
    "IEFA": "iShares Core MSCI EAFE ETF",
    "SGOV": "iShares 0-3 Month Treasury Bond ETF",
    "TFLO": "iShares Treasury Floating Rate Bond ETF",
    "QQQ":  "Invesco QQQ Trust",
    "VTI":  "Vanguard Total Stock Market ETF",
    "VEA":  "Vanguard FTSE Developed Markets ETF",
    "BND":  "Vanguard Total Bond Market ETF",
    "AGG":  "iShares Core U.S. Aggregate Bond ETF",
    "IVV":  "iShares Core S&P 500 ETF",
    "VOO":  "Vanguard S&P 500 ETF",
    "GLD":  "SPDR Gold Shares",
    "SLV":  "iShares Silver Trust",
}


# ── BCB PTAX: taxa de câmbio histórica ───────────────────────────────────────

def _fetch_ptax(trade_date: datetime) -> float:
    """
    Busca a taxa PTAX (USD/BRL — cotação de compra) do Banco Central
    para a data da operação. Retrocede até 5 dias úteis em caso de feriado.
    Fallback: Yahoo Finance USDBRL=X; se também falhar, usa 5.70.

    A taxa é retornada apenas como informação ao frontend/importação.
    A Transaction da Nomad é persistida em USD para manter coerência com currency.
    """
    for delta in range(6):
        d = trade_date - timedelta(days=delta)
        date_str = d.strftime("%m-%d-%Y")   # formato exigido pela API BCB
        url = (
            "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
            f"CotacaoDolarDia(dataCotacao=@dataCotacao)?"
            f"@dataCotacao='{date_str}'&$format=json&$select=cotacaoCompra"
        )
        try:
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            data = r.json().get("value", [])
            if data:
                return float(data[-1]["cotacaoCompra"])
        except Exception:
            continue

    # Fallback: Yahoo Finance
    try:
        import yfinance as yf
        df = yf.download(
            "USDBRL=X", period="5d", interval="1d",
            auto_adjust=True, progress=False,
        )
        if not df.empty:
            return float(df["Close"].dropna().iloc[-1])
    except Exception:
        pass

    return 5.70   # último recurso


# ── Helpers gerais ────────────────────────────────────────────────────────────

def _to_float(s: Any) -> float:
    if s is None:
        return 0.0
    try:
        return float(str(s).replace(",", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return 0.0


def _parse_apex_date(s: str) -> datetime:
    """YYYY-MM-DD → datetime UTC"""
    return datetime.strptime(s.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _parse_dw_date(s: str) -> datetime:
    """M/D/YYYY → datetime UTC"""
    return datetime.strptime(s.strip(), "%m/%d/%Y").replace(tzinfo=timezone.utc)


def _make_ext_id(prefix: str, *parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return f"{prefix}-" + hashlib.md5(raw.encode()).hexdigest()[:16]


# ── Extração de texto do PDF ──────────────────────────────────────────────────

def _extract_text(pdf_bytes: bytes) -> str:
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages: list[str] = []
            for page in pdf.pages:
                text = page.extract_text() or ""
                pages.append(text)
        return "\n".join(pages)
    except ImportError:
        raise RuntimeError(
            "pdfplumber não instalado. Adicione 'pdfplumber' ao requirements.txt do backend."
        )


def _is_apex_format(text: str) -> bool:
    """
    Detecta o formato Apex Clearing.

    Não exige o nome "Apex" ou "Nomad" no texto — esses aparecem como logo
    vetorial/imagem em muitos PDFs e pdfplumber não os extrai como string.

    Identificadores estruturais confiáveis:
    - Cabeçalhos "Trade Date" + "Settle Date"  (ou ausentes, mas datas ISO presentes)
    - Datas no formato ISO 8601: YYYY-MM-DD (exclusivo do Apex; DriveWealth usa M/D/YYYY)
    - "You Bought" / "You Sold"  (presente na maioria dos PDFs Apex)
    - Linha de dados com par de datas ISO + ticker maiúsculo
    """
    has_iso_pair = bool(re.search(r"\d{4}-\d{2}-\d{2}\s+\d{4}-\d{2}-\d{2}", text))
    has_iso_data = bool(re.search(r"\d{4}-\d{2}-\d{2}\s+\d{4}-\d{2}-\d{2}\s+[A-Z]{2,6}", text))
    has_action   = "You Bought" in text or "You Sold" in text
    has_headers  = "Trade Date" in text and "Settle Date" in text
    # Condição: datas ISO no formato correto + pelo menos mais um indicador
    return has_iso_pair and (has_iso_data or has_action or has_headers)


def _is_drivewealth_format(text: str) -> bool:
    return "Principal Amount" in text and "DriveWealth" in text


# ── Parser Formato Apex Clearing (2026+) ─────────────────────────────────────

def _parse_apex(text: str) -> list[dict]:
    """
    Cabeçalho da tabela:
      Trade Date | Settle Date | Symbol | Quantity | Price |
      Gross Amount | Commission | Transaction Fee | Add'l Fees | Net Amount

    Linha de dados (exemplo):
      2026-04-01 2026-04-02 IEFA 2.04708 91.97 188.27 0.00 0.00 0.00 188.27
      DESC: ISHARES TR CORE MSCI EAFE  Trade#: 16G9QTQS40E  CAP: AGENCY

    Detecta "You Bought" / "You Sold" para definir direção.
    """
    trades: list[dict] = []
    lines = text.split("\n")

    # Regex para linha principal de dados
    row_re = re.compile(
        r"(\d{4}-\d{2}-\d{2})\s+(\d{4}-\d{2}-\d{2})\s+"   # trade_date, settle_date
        r"([A-Z]{1,10})\s+"                                  # symbol
        r"([\d.]+)\s+([\d.]+)\s+"                            # quantity, price
        r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+"     # gross, comm, tx_fee, add_fees
        r"([\d.]+)"                                           # net_amount
    )
    desc_re = re.compile(
        r"DESC:\s*(.+?)(?:\s+Trade#:\s*(\S+))?(?:\s+CAP:|$)"
    )

    current_action = "buy"   # padrão; atualizado pelo bloco "You Bought/Sold"

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()

        # Detecta direção
        if "You Bought" in line or "you bought" in line.lower():
            current_action = "buy"
        elif "You Sold" in line or "you sold" in line.lower():
            current_action = "sell"

        m = row_re.search(line)
        if not m:
            continue

        (trade_date_str, settle_date_str, symbol,
         qty_s, price_s, gross_s, comm_s, tx_fee_s, add_s, net_s) = m.groups()

        # Linha de descrição (logo abaixo)
        desc = _NAME_MAP.get(symbol.upper(), symbol)
        trade_num = ""
        if i + 1 < len(lines):
            dm = desc_re.search(lines[i + 1])
            if dm:
                desc = dm.group(1).strip() or desc
                trade_num = dm.group(2) or ""

        # ID externo único: prefere Trade# do PDF; fallback em hash dos campos
        ext_raw = trade_num if trade_num else f"{trade_date_str}|{symbol}|{qty_s}|{price_s}|{net_s}"
        ext_id = _make_ext_id("nomad-apex", ext_raw)

        trades.append({
            "symbol":     symbol.upper(),
            "name":       desc,
            "action":     current_action,
            "quantity":   _to_float(qty_s),
            "price_usd":  _to_float(price_s),
            "net_usd":    _to_float(net_s),
            "trade_date": _parse_apex_date(trade_date_str),
            "ext_id":     ext_id,
        })

    return trades


# ── Parser Formato DriveWealth (até 2025) ────────────────────────────────────

def _parse_drivewealth(text: str) -> list[dict]:
    """
    Cabeçalho da tabela:
      Symbol | Security | A/CType | Action | Execution Time |
      Quantity | Price | Trade Date | Settle Date | Capacity

    Linha de dados (exemplo):
      SGOV ISHARES TR 0-3 MNTH TREASRY M Buy 3:59:07 PM 8 100.4672 9/8/2025 9/9/2025 Agency

    Net Amount aparece em linhas subsequentes:
      Net Amount $803.74
    """
    trades: list[dict] = []
    lines = text.split("\n")

    # Padrão: TICKER  Nome...  [M|C]  [Buy|Sell]  HH:MM:SS PM  qty  price  M/D/YYYY  M/D/YYYY
    # Qty pode ser negativo em vendas: -35 ou -0.62426206
    row_re = re.compile(
        r"^([A-Z]{2,10})\s+"            # Symbol
        r"(.+?)\s+"                      # Security description (lazy)
        r"(?:M|C)\s+"                   # A/CType
        r"(Buy|Sell)\s+"                # Action
        r"\d+:\d+:\d+\s+(?:AM|PM)\s+"  # Execution Time
        r"(-?[\d.]+)\s+"               # Quantity (negativo em Sells)
        r"([\d.]+)\s+"                  # Price
        r"(\d+/\d+/\d{4})\s+"          # Trade Date
        r"(\d+/\d+/\d{4})"             # Settle Date
    )
    # Net Amount pode ser negativo em vendas: "$803.74"  ou "($1,767.54)"
    net_re = re.compile(r"Net Amount\s+(\(?\$?[\d,]+(?:\.\d+)?\)?)")

    for i, raw_line in enumerate(lines):
        m = row_re.match(raw_line.strip())
        if not m:
            continue

        symbol, desc, action, qty_s, price_s, trade_date_str, _ = m.groups()
        symbol = symbol.upper()
        qty_abs = abs(_to_float(qty_s))   # qty é negativo em Sells — guardamos absoluto

        # Procura Net Amount nas próximas 8 linhas
        # Formatos: "$803.74"  ou  "($1,767.54)"  (parênteses = negativo para Sells)
        net_usd = qty_abs * _to_float(price_s)   # fallback calculado
        for j in range(i + 1, min(i + 9, len(lines))):
            nm = net_re.search(lines[j])
            if nm:
                raw = nm.group(1)
                # Remove "$", "(" e ")" para extrair o valor numérico
                net_usd = abs(_to_float(raw.replace("(", "").replace(")", "").replace("$", "")))
                break

        # Se houver mais de um lote (fracionário + inteiro) com a mesma date/symbol,
        # eles terão IDs diferentes pois qty/price diferem.
        ext_id = _make_ext_id("nomad-dw", trade_date_str, symbol, qty_s, price_s)

        full_name = _NAME_MAP.get(symbol, desc.strip() or symbol)

        trades.append({
            "symbol":     symbol,
            "name":       full_name,
            "action":     action.lower(),
            "quantity":   qty_abs,
            "price_usd":  _to_float(price_s),
            "net_usd":    net_usd,           # sempre positivo; action define direção
            "trade_date": _parse_dw_date(trade_date_str),
            "ext_id":     ext_id,
        })

    return trades


# ── Helpers de banco de dados ─────────────────────────────────────────────────

def _get_or_create_institution(db: Session) -> Institution:
    inst = db.query(Institution).filter_by(code="NOMAD").first()
    if not inst:
        inst = Institution(
            name="Nomad Investment Services Inc.",
            code="NOMAD",
            country="US",
            base_currency="USD",
        )
        db.add(inst)
        db.flush()
    return inst


def _get_or_create_account(db: Session, institution: Institution) -> Account:
    account = db.query(Account).filter_by(name="Nomad - Carteira Internacional").first()
    if not account:
        account = Account(
            institution_id=institution.id,
            name="Nomad - Carteira Internacional",
            type="brokerage",
            currency="USD",
        )
        db.add(account)
        db.flush()
    return account


def _get_or_create_asset(db: Session, symbol: str, name: str) -> Asset:
    asset = db.query(Asset).filter_by(ticker=symbol).first()
    if not asset:
        asset = Asset(
            ticker=symbol,
            name=name or _NAME_MAP.get(symbol, symbol),
            type=_ETF_TYPE,
            currency="USD",
            country="US",
        )
        db.add(asset)
        db.flush()
    else:
        # Atualiza nome se estava genérico
        if (not asset.name or asset.name == symbol) and name:
            asset.name = name
    return asset


# ── Ponto de entrada público ──────────────────────────────────────────────────

def parse_nomad_pdf(file_bytes: bytes, filename: str, db: Session) -> dict:
    """
    Processa UM PDF de confirmação da Nomad.
    Retorna dict com estatísticas: transactions, duplicates, skipped, errors, ptax_used.
    """
    stats: dict = {
        "transactions": 0,
        "duplicates":   0,
        "skipped":      0,
        "errors":       [],
        "ptax_used":    {},     # {date_str: rate} — informativo para o frontend
    }

    # 1. Extrair texto
    try:
        text = _extract_text(file_bytes)
    except Exception as e:
        stats["errors"].append(f"[{filename}] Erro ao ler PDF: {e}")
        return stats

    # 2. Detectar formato e parsear
    if _is_apex_format(text):
        trades = _parse_apex(text)
        fmt = "Apex Clearing"
    elif _is_drivewealth_format(text):
        trades = _parse_drivewealth(text)
        fmt = "DriveWealth"
    else:
        # Inclui trecho do texto extraído para facilitar diagnóstico
        snippet = " | ".join(text.split()[:40]) if text.strip() else "(texto vazio)"
        stats["errors"].append(
            f"[{filename}] Formato de PDF não reconhecido. "
            f"Primeiras palavras extraídas: {snippet}"
        )
        return stats

    if not trades:
        stats["errors"].append(f"[{filename}] ({fmt}) Nenhuma negociação encontrada.")
        return stats

    # 3. Preparar entidades de banco de dados
    institution = _get_or_create_institution(db)
    account     = _get_or_create_account(db, institution)

    # 4. Cache de PTAX por data (evita múltiplas chamadas à API do BCB)
    ptax_cache: dict[str, float] = {}

    for trade in trades:
        try:
            # Deduplicação
            existing = db.query(Transaction).filter_by(external_id=trade["ext_id"]).first()
            if existing:
                stats["duplicates"] += 1
                continue

            # PTAX informativa para retorno ao frontend. O valor persistido em
            # Transaction permanece em USD para manter total/currency coerentes.
            date_key = trade["trade_date"].strftime("%Y-%m-%d")
            if date_key not in ptax_cache:
                ptax_cache[date_key] = _fetch_ptax(trade["trade_date"])
            ptax = ptax_cache[date_key]
            stats["ptax_used"][date_key] = ptax

            # Valores — net_usd é sempre positivo (absoluto); action define direção.
            # Não converter para BRL aqui: o dashboard converte ativos USD na exibição.
            net_usd = round(float(trade["net_usd"]), 2)
            if net_usd == 0:
                stats["skipped"] += 1
                continue

            # Asset
            asset = _get_or_create_asset(db, trade["symbol"], trade["name"])

            # Transaction
            try:
                sp = db.begin_nested()
                tx = Transaction(
                    account_id = account.id,
                    asset_id   = asset.id,
                    type       = "buy" if trade["action"] == "buy" else "sell",
                    quantity   = trade["quantity"],
                    price      = trade["price_usd"],   # preço original em USD
                    total      = net_usd,              # valor líquido original em USD
                    currency   = "USD",                # price/total estão em USD
                    date       = trade["trade_date"],
                    external_id= trade["ext_id"],
                )
                db.add(tx)
                db.flush()
                sp.commit()
                stats["transactions"] += 1
            except Exception as e:
                sp.rollback()
                if "unique" in str(e).lower() or "duplicate" in str(e).lower():
                    stats["duplicates"] += 1
                else:
                    stats["errors"].append(f"[{filename}] {trade['symbol']}: {e}")

        except Exception as e:
            stats["errors"].append(f"[{filename}] Erro em {trade.get('symbol', '?')}: {e}")

    db.commit()
    return stats


def list_nomad_transactions(db: Session) -> list[dict]:
    """Lista operações importadas da Nomad para auditoria no app/API."""
    rows = (
        db.query(Transaction, Asset)
        .join(Asset, Asset.id == Transaction.asset_id)
        .filter(Transaction.external_id.like("nomad-%"))
        .order_by(Transaction.date.desc(), Asset.ticker.asc(), Transaction.id.desc())
        .all()
    )
    return [
        {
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
        }
        for tx, asset in rows
    ]


def summarize_nomad_positions(db: Session) -> list[dict]:
    """Consolida posição Nomad por ETF usando buy como entrada e sell como saída."""
    transactions = list_nomad_transactions(db)
    positions: dict[str, dict] = {}
    for tx in transactions:
        ticker = tx["ticker"]
        pos = positions.setdefault(
            ticker,
            {
                "ticker": ticker,
                "asset_name": tx["asset_name"],
                "quantity": 0.0,
                "buys_usd": 0.0,
                "sells_usd": 0.0,
                "net_invested_usd": 0.0,
                "transactions": 0,
            },
        )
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
    """
    Remove somente operações importadas da Nomad.

    Critério conservador: external_id iniciado por 'nomad-'. Não remove ativos,
    contas ou instituições para evitar impacto em lançamentos manuais ou futuros.
    """
    txs = db.query(Transaction).filter(Transaction.external_id.like("nomad-%")).all()
    deleted = len(txs)
    for tx in txs:
        db.delete(tx)
    db.commit()
    return {"deleted_transactions": deleted}
