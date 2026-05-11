"""
Parser do Relatório Consolidado da XP Investimentos.

Suporta dois formatos:
  - Anual  : relatorio-consolidado-anual-{ano}.xlsx        → data = 31/12/{ano}
  - Mensal : relatorio-consolidado-mensal-{ano}-{mes}.xlsx → data = último dia do mês

Abas processadas:
  Posição - Ações          → asset_type = "stock"
  Posição - Empréstimos    → asset_type = "stock", is_loaned = True
  Posição - ETF            → asset_type = "etf"
  Posição - Fundos         → asset_type = "fii" (FIIs) ou "fundo_rf" (Fundos RF)
  Posição - Renda Fixa     → asset_type = "renda_fixa" (CDB/LCI…) ou "fundo_rf" (CFF)
  Posição - Tesouro Direto → asset_type = "tesouro"
  Proventos Recebidos      → Income (dividendos, JCP, rendimentos) — deduplica contra B3
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from io import BytesIO
from typing import Any

import openpyxl
from sqlalchemy.orm import Session

from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.income import Income
from app.db.models.institution import Institution
from app.db.models.xp_position import XPPosition

# ── Meses em português ────────────────────────────────────────────────────────
_MONTHS_PT: dict[str, int] = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3,
    "abril": 4, "maio": 5, "junho": 6, "julho": 7,
    "agosto": 8, "setembro": 9, "outubro": 10,
    "novembro": 11, "dezembro": 12,
}


# ── Utilitários ───────────────────────────────────────────────────────────────

def _parse_report_date(filename: str) -> date:
    """Infere a data de referência do nome do arquivo."""
    name = filename.lower().replace(".xlsx", "")

    # Mensal: relatorio-consolidado-mensal-2026-janeiro
    m = re.search(r"mensal-(\d{4})-([a-záéíóúç]+)", name)
    if m:
        year = int(m.group(1))
        month = _MONTHS_PT.get(m.group(2), 1)
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day)

    # Anual: relatorio-consolidado-anual-2025
    m = re.search(r"anual-(\d{4})", name)
    if m:
        return date(int(m.group(1)), 12, 31)

    # Fallback: hoje
    return date.today()


def _extract_ticker_name(produto: str) -> tuple[str, str]:
    """
    Extrai (ticker, nome) do campo Produto.
    Ex: 'BBAS3 - BCO BRASIL S.A.   ' → ('BBAS3', 'BCO BRASIL S.A.')
    Ex: 'CDB - BANCO BMG S/A'        → ('CDB-BMG', 'BANCO BMG S/A')
    Ex: 'Tesouro IPCA+ 2029'         → handled by caller
    """
    if not produto or not isinstance(produto, str):
        return ("?", "")
    produto = produto.strip()
    if " - " in produto:
        parts = produto.split(" - ", 1)
        ticker = parts[0].strip()
        name = parts[1].strip()
        return ticker, name
    return produto.strip(), produto.strip()


def _tesouro_ticker(product_name: str, maturity_str: Any) -> tuple[str, str]:
    """Cria um código curto legível para títulos do Tesouro Direto."""
    name = str(product_name).strip()
    upper = name.upper()

    # Extrai ano de vencimento de "15/12/2030" ou "2030"
    year_suffix = ""
    if maturity_str:
        mat = str(maturity_str).strip()
        m = re.search(r"(\d{4})", mat)
        if m:
            year_suffix = m.group(1)

    if "SELIC" in upper:
        return f"TSELIC{year_suffix}", name
    elif "IPCA" in upper and "EDUCA" not in upper and "RENDA" not in upper:
        return f"TIPCA{year_suffix}", name
    elif "PREFIXADO" in upper or "PRÉ" in upper:
        return f"TPRE{year_suffix}", name
    elif "EDUCA" in upper:
        return f"TEDUCA{year_suffix}", name
    elif "RENDA" in upper:
        return f"TRENDA{year_suffix}", name
    else:
        return f"TESOUR{year_suffix}", name


def _decimal(val: Any) -> float | None:
    """Converte valor para float, retorna None se inválido."""
    if val is None or val == "-" or val == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _rows(ws, skip_header: int = 1):
    """Itera linhas de uma aba, pulando o cabeçalho e linhas vazias."""
    for row in ws.iter_rows(min_row=1 + skip_header, values_only=True):
        if not row or row[0] is None or str(row[0]).strip() == "":
            continue
        yield row


# ── Parsers por aba ───────────────────────────────────────────────────────────

def _parse_acoes(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - Ações
    Colunas: Produto | Inst. | Conta | CódNeg | CNPJ | ISIN | Tipo |
             Escriturador | Qtd | QtdDisp | QtdIndispon | Motivo | PreçoFech | ValorAtualizado
    """
    positions = []
    for row in _rows(ws):
        ticker_raw, name = _extract_ticker_name(row[0])
        ticker = ticker_raw.upper().strip()
        qty = _decimal(row[8])
        price = _decimal(row[12])
        value = _decimal(row[13])
        if qty is None or qty <= 0:
            continue
        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type="stock",
            quantity=qty,
            market_price=price,
            market_value=value,
            invested_value=None,
            is_loaned=False,
            institution=institution,
        ))
    return positions


def _parse_emprestimos(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - Empréstimos
    Colunas: Produto | Inst. | Natureza | NContrato | Modalidade | OPA |
             LiqAntecip | Taxa | Comissão | DataReg | DataVenc | Qtd | PreçoFech | ValorAtualizado
    O investidor É O DONO do ativo emprestado — must be included in portfolio.
    """
    positions = []
    for row in _rows(ws):
        ticker_raw, name = _extract_ticker_name(row[0])
        ticker = ticker_raw.upper().strip()
        qty = _decimal(row[11])
        price = _decimal(row[12])
        value = _decimal(row[13])
        if qty is None or qty <= 0:
            continue
        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type="stock",
            quantity=qty,
            market_price=price,
            market_value=value,
            invested_value=None,
            is_loaned=True,
            institution=institution,
        ))
    return positions


def _parse_etf(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - ETF
    Colunas: Produto | Inst. | Conta | CódNeg | CNPJ | ISIN | Tipo |
             Qtd | QtdDisp | QtdIndispon | Motivo | PreçoFech | ValorAtualizado
    """
    positions = []
    for row in _rows(ws):
        ticker_raw, name = _extract_ticker_name(row[0])
        ticker = ticker_raw.upper().strip()
        qty = _decimal(row[7])
        price = _decimal(row[11])
        value = _decimal(row[12])
        if qty is None or qty <= 0:
            continue
        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type="etf",
            quantity=qty,
            market_price=price,
            market_value=value,
            invested_value=None,
            is_loaned=False,
            institution=institution,
        ))
    return positions


_FUNDO_RF_KEYWORDS = ("renda fixa", "rf", "firf", "ficrf", "fic rf")


def _is_fundo_rf(tipo_str: str) -> bool:
    t = (tipo_str or "").strip().lower()
    return any(kw in t for kw in _FUNDO_RF_KEYWORDS)


def _parse_fundos(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - Fundos  (FIIs listados em bolsa e Fundos de Renda Fixa)
    Colunas: Produto | Inst. | Conta | CódNeg | CNPJ | ISIN | Tipo |
             Administrador | Qtd | QtdDisp | QtdIndispon | Motivo | PreçoFech | ValorAtualizado
    Tipo (col 6) diferencia FII de Fundo RF.
    """
    positions = []
    for row in _rows(ws):
        ticker_raw, name = _extract_ticker_name(row[0])
        ticker = ticker_raw.upper().strip()
        tipo_col = str(row[6]).strip() if len(row) > 6 and row[6] else ""
        qty = _decimal(row[8])
        price = _decimal(row[12])
        value = _decimal(row[13])
        if qty is None or qty <= 0:
            continue
        asset_type = "fundo_rf" if _is_fundo_rf(tipo_col) else "fii"
        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type=asset_type,
            quantity=qty,
            market_price=price,
            market_value=value,
            invested_value=None,
            is_loaned=False,
            institution=institution,
        ))
    return positions


def _parse_renda_fixa(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - Renda Fixa
    Colunas: Produto | Inst. | Emissor | Código | Indexador | TipoRegime |
             DataEmissão | Vencimento | Qtd | QtdDisp | QtdIndispon | Motivo |
             Contraparte | PreçoMTM | ValorMTM | PreçoCurva | ValorCurva | ...
    invested_value = ValorCurva (col 16) — custo mais próximo do valor aportado
    """
    positions = []
    for row in _rows(ws):
        produto = str(row[0]).strip() if row[0] else ""
        if not produto:
            continue
        # Ticker = tipo + emissor curto
        tipo = produto.split(" - ")[0].strip() if " - " in produto else produto[:10]
        emissor = str(row[2]).strip() if row[2] else ""
        codigo = str(row[3]).strip() if row[3] else ""

        # Usa código como ticker único
        ticker = codigo.upper() if codigo and codigo != "-" else tipo.upper()
        name = f"{tipo} — {emissor}" if emissor else tipo

        qty = _decimal(row[8])
        invested = _decimal(row[16])  # Valor Atualizado CURVA
        if qty is None or qty <= 0:
            continue
        if invested is None or invested <= 0:
            invested = _decimal(row[14])  # fallback: MTM

        # CFF (Certificado de Fundo Fechado) é fundo de investimento, não crédito direto
        atype = "fundo_rf" if tipo.upper().startswith("CFF") else "renda_fixa"

        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type=atype,
            quantity=qty,
            market_price=None,
            market_value=invested,
            invested_value=invested,
            is_loaned=False,
            institution=institution,
        ))
    return positions


def _parse_tesouro(ws, report_date: date, institution: str) -> list[XPPosition]:
    """
    Aba: Posição - Tesouro Direto
    Colunas: Produto | Inst. | ISIN | Indexador | Vencimento | Qtd | QtdDisp |
             QtdIndispon | Motivo | ValorAplicado | ValorBruto | ValorLíquido | ValorAtualizado
    invested_value = ValorAplicado (col 9)
    """
    positions = []
    for row in _rows(ws):
        produto = row[0]
        if not produto or not isinstance(produto, str):
            continue
        maturity = row[4]
        ticker, name = _tesouro_ticker(produto, maturity)
        qty = _decimal(row[5])
        invested = _decimal(row[9])   # Valor Aplicado
        market = _decimal(row[12])    # Valor Atualizado
        if qty is None or qty <= 0:
            continue
        positions.append(XPPosition(
            report_date=report_date,
            ticker=ticker,
            asset_name=name,
            asset_type="tesouro",
            quantity=qty,
            market_price=None,
            market_value=market,
            invested_value=invested,
            is_loaned=False,
            institution=institution,
        ))
    return positions


# ── Proventos Recebidos ───────────────────────────────────────────────────────

_XP_INCOME_TYPE_MAP: dict[str, str] = {
    "juros sobre capital próprio": "jcp",
    "jcp": "jcp",
    "rendimento": "rendimento",
    "dividendo": "dividend",
    "dividendo - ação": "dividend",
    "reembolso": "rendimento",
    "pagamento de prêmio/rendimentos": "rendimento",
    "pagamento de rendimentos": "rendimento",
    "amortização": "rendimento",
}

# Prefixos genéricos de produto (não são tickers de ativos)
_GENERIC_TICKER_PREFIXES = {"CDB", "LCI", "LCA", "CFF", "CRI", "CRA", "LF", "LC", "DEB", "CCB"}


def _get_or_create_xp_account(db: Session, institution_name: str) -> Account:
    account = db.query(Account).filter_by(name="XP - Proventos").first()
    if not account:
        inst = db.query(Institution).filter_by(code="XP").first()
        if not inst:
            inst = Institution(
                name=institution_name or "XP Investimentos",
                code="XP",
                country="BR",
                base_currency="BRL",
            )
            db.add(inst)
            db.flush()
        account = Account(
            institution_id=inst.id,
            name="XP - Proventos",
            type="brokerage",
            currency="BRL",
        )
        db.add(account)
        db.flush()
    return account


def _parse_proventos(ws, db: Session, account_id: int) -> dict:
    """
    Aba: Proventos Recebidos
    Colunas: Produto | Pagamento | Tipo de Evento | Instituição | Quantidade | Preço unitário | Valor líquido

    Deduplicação: se já existir um Income com mesmo (asset_id, date, type) no banco —
    independentemente da fonte — o registro é ignorado.
    Isso evita duplicatas quando o mesmo provento veio do arquivo B3 Movimentação.
    """
    from datetime import datetime, timezone

    stats = {"incomes": 0, "skipped": 0, "duplicates": 0, "errors": []}

    for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True)):
        if not row or row[0] is None:
            continue
        produto_raw = str(row[0]).strip()
        if not produto_raw or produto_raw.lower() in ("produto", "total", "-"):
            continue

        try:
            pagamento_raw = row[1]
            tipo_evento   = str(row[2]).strip() if row[2] else ""
            valor_raw     = row[6]  # Valor líquido (col G)

            if not pagamento_raw or not tipo_evento or valor_raw is None:
                stats["skipped"] += 1
                continue

            # Ticker: primeira parte antes de " - "
            ticker = (produto_raw.split(" - ")[0].strip().upper()
                      if " - " in produto_raw else produto_raw[:10].strip().upper())

            # Ignora produtos genéricos (CDB, CFF, etc.) — não têm ticker no banco
            if ticker in _GENERIC_TICKER_PREFIXES:
                stats["skipped"] += 1
                continue

            # Tipo de renda
            income_type = _XP_INCOME_TYPE_MAP.get(tipo_evento.strip().lower())
            if income_type is None:
                stats["skipped"] += 1
                continue

            # Valor líquido
            amount = _decimal(valor_raw)
            if amount is None or amount <= 0:
                stats["skipped"] += 1
                continue

            # Data de pagamento
            if isinstance(pagamento_raw, (date, datetime)):
                dt = pagamento_raw
                if isinstance(dt, date) and not isinstance(dt, datetime):
                    dt = datetime(dt.year, dt.month, dt.day)
                pay_date = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
            else:
                pay_date = datetime.strptime(
                    str(pagamento_raw).strip(), "%d/%m/%Y"
                ).replace(tzinfo=timezone.utc)

            # Busca asset pelo ticker
            asset = db.query(Asset).filter_by(ticker=ticker).first()
            if not asset:
                stats["skipped"] += 1
                continue

            # Deduplicação: qualquer registro com mesmo asset+data+tipo já existe?
            existing = db.query(Income).filter_by(
                asset_id=asset.id,
                date=pay_date,
                type=income_type,
            ).first()
            if existing:
                stats["duplicates"] += 1
                continue

            income = Income(
                account_id=account_id,
                asset_id=asset.id,
                amount=amount,
                currency="BRL",
                date=pay_date,
                type=income_type,
            )
            db.add(income)
            db.flush()
            stats["incomes"] += 1

        except Exception as e:
            stats["errors"].append(f"Linha {i + 2}: {e}")

    return stats


# ── Função principal ──────────────────────────────────────────────────────────

def parse_xp_consolidado(content: bytes, filename: str, db: Session) -> dict:
    """
    Importa um Relatório Consolidado da XP.
    Apaga as posições anteriores com a mesma report_date antes de inserir.
    Retorna estatísticas da operação.
    """
    report_date = _parse_report_date(filename)

    wb = openpyxl.load_workbook(BytesIO(content), data_only=True)

    # Detecta instituição pela primeira aba disponível
    institution = "XP Investimentos"
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(min_row=2, max_row=2, values_only=True):
            if row and len(row) > 1 and row[1] and isinstance(row[1], str):
                institution = row[1].strip()
                break
        break

    all_positions: list[XPPosition] = []

    # Normaliza nomes de abas (remove acentos para comparação)
    def _norm(s: str) -> str:
        import unicodedata
        return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()

    sheet_map = {_norm(ws.title): ws for ws in wb.worksheets}

    parsers = [
        ("posicao - acoes",          _parse_acoes,       "stock"),
        ("posicao - emprestimos",     _parse_emprestimos, "stock"),
        ("posicao - etf",             _parse_etf,         "etf"),
        ("posicao - fundos",          _parse_fundos,      "fii"),
        ("posicao - renda fixa",      _parse_renda_fixa,  "renda_fixa"),
        ("posicao - tesouro direto",  _parse_tesouro,     "tesouro"),
    ]

    for norm_name, parser_fn, _ in parsers:
        ws = sheet_map.get(norm_name)
        if ws:
            positions = parser_fn(ws, report_date, institution)
            all_positions.extend(positions)

    # Remove snapshot anterior com mesma data (re-import seguro)
    deleted = db.query(XPPosition).filter(
        XPPosition.report_date == report_date
    ).delete()
    db.flush()

    for pos in all_positions:
        db.add(pos)

    # ── Proventos Recebidos ────────────────────────────────────────────────────
    income_stats = {"incomes": 0, "skipped": 0, "duplicates": 0, "errors": []}
    ws_prov = sheet_map.get("proventos recebidos")
    if ws_prov:
        xp_account = _get_or_create_xp_account(db, institution)
        income_stats = _parse_proventos(ws_prov, db, xp_account.id)

    db.commit()

    all_errors = income_stats.get("errors", [])
    return {
        "report_date": report_date.isoformat(),
        "positions_imported": len(all_positions),
        "positions_replaced": deleted,
        "incomes_imported": income_stats["incomes"],
        "incomes_duplicates": income_stats["duplicates"],
        "incomes_skipped": income_stats["skipped"],
        "institution": institution,
        "errors": all_errors,
    }
