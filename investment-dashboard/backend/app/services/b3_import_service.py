"""
Parser do arquivo de Movimentação exportado pelo portal da B3.
(investidor.b3.com.br → Extratos e Informativos → Movimentação)

Formato esperado: Excel (.xlsx) com aba "Movimentação" e colunas:
Entrada/Saída | Data | Movimentação | Produto | Instituição | Quantidade | Preço unitário | Valor da Operação
"""
from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from typing import Optional

import openpyxl
from sqlalchemy.orm import Session

from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.income import Income
from app.db.models.institution import Institution
from app.db.models.transaction import Transaction


# ── Mapeamento de tipos de movimentação ───────────────────────────────────────

TRANSACTION_TYPES = {
    "compra": "buy",
    "transferência - liquidação_credito": "buy",
    "transferência - liquidação_debito": "sell",
    "transferência_credito": "transfer_in",
    "transferência_debito": "transfer_out",
    "bonificação em ativos": "buy",
    "desdobro": "split",
    "mda compra/venda definitiva mercado primario_credito": "buy",
    "mda compra/venda definitiva mercado primario_debito": "sell",
    "aplicação": "buy",
    "resgate antecipado": "sell",
    "fração em ativos": "buy",
    "leilão de fração": "sell",
}

INCOME_TYPES = {
    "dividendo": "dividend",
    "juros sobre capital próprio": "jcp",
    "rendimento": "rendimento",
    "reembolso": "rendimento",
    "pagamento de prêmio/rendimentos": "rendimento",
    "pagamento de rendimentos": "rendimento",
    "direito de subscrição": "rendimento",
    "direitos de subscrição - não exercido": "rendimento",
    "cessão de direitos": "rendimento",
    "cessão de direitos - solicitada": "rendimento",
}

SKIP_TYPES = {
    "empréstimo",
    "atualização",
    "transf. sem financeiro",
    # Compras/vendas via liquidação — já cobertas pelo arquivo de Negociação
    "transferência - liquidação_credito",
    "transferência - liquidação_debito",
    "compra",
    "venda",
}

ASSET_TYPE_MAP = {
    "11": "fii",
    "11b": "fii",
}


def _get_asset_type(ticker: str) -> str:
    suffix = ticker[4:].lower() if len(ticker) > 4 else ""
    return ASSET_TYPE_MAP.get(suffix, "stock")


def _parse_ticker(produto: str) -> str:
    """Extrai o ticker do campo Produto. Ex: 'BBAS3 - BANCO DO BRASIL' → 'BBAS3'"""
    return produto.split(" - ")[0].strip().upper()


def _parse_date(raw: str) -> datetime:
    """Converte 'DD/MM/YYYY' para datetime UTC."""
    return datetime.strptime(str(raw).strip(), "%d/%m/%Y").replace(tzinfo=timezone.utc)


def _to_float(value) -> Optional[float]:
    if value is None or str(value).strip() in ("-", "", "None"):
        return None
    try:
        return float(str(value).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _make_external_id(date: str, mov: str, produto: str, entrada: str, qtd, valor) -> str:
    raw = f"{date}|{mov}|{produto}|{entrada}|{qtd}|{valor}"
    return "b3-" + hashlib.md5(raw.encode()).hexdigest()[:16]


def _get_or_create_institution(db: Session) -> Institution:
    inst = db.query(Institution).filter_by(code="B3").first()
    if not inst:
        inst = Institution(name="B3 - Custódia Consolidada", code="B3", country="BR", base_currency="BRL")
        db.add(inst)
        db.flush()
    return inst


def _get_or_create_account(db: Session, institution: Institution) -> Account:
    account = db.query(Account).filter_by(name="B3 - Carteira Consolidada").first()
    if not account:
        account = Account(
            institution_id=institution.id,
            name="B3 - Carteira Consolidada",
            type="brokerage",
            currency="BRL",
        )
        db.add(account)
        db.flush()
    return account


def _get_or_create_asset(db: Session, ticker: str, nome: str) -> Asset:
    asset = db.query(Asset).filter_by(ticker=ticker).first()
    if not asset:
        asset = Asset(
            ticker=ticker,
            name=nome[:150],
            type=_get_asset_type(ticker),
            currency="BRL",
            country="BR",
        )
        db.add(asset)
        db.flush()
    return asset


def parse_b3_movimentacao(file_bytes: bytes, db: Session) -> dict:
    """
    Processa o arquivo de movimentação da B3 e persiste no banco.
    Retorna um resumo com contadores e erros.
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes))

    # Aceita tanto 'Movimentação' quanto variações com encoding
    sheet = None
    for name in wb.sheetnames:
        if "movimenta" in name.lower():
            sheet = wb[name]
            break
    if sheet is None:
        raise ValueError(f"Aba 'Movimentação' não encontrada. Abas disponíveis: {wb.sheetnames}")

    institution = _get_or_create_institution(db)
    account = _get_or_create_account(db, institution)

    stats = {"transactions": 0, "incomes": 0, "skipped": 0, "errors": [], "duplicates": 0}

    for i, row in enumerate(sheet.iter_rows(values_only=True)):
        if i == 0:
            continue  # cabeçalho

        try:
            entrada, data, mov, produto, inst, qtd_raw, preco_raw, valor_raw = row[:8]

            if not mov or not produto or not data:
                continue

            mov_clean = str(mov).strip()
            mov_lower = mov_clean.lower()
            entrada_lower = str(entrada).strip().lower() if entrada else ""

            # Ignorar tipos irrelevantes
            # Verifica tanto o tipo isolado quanto o tipo+entrada (chave composta)
            chave_skip = f"{mov_lower}_{entrada_lower}" if entrada_lower else mov_lower
            if mov_lower in SKIP_TYPES or chave_skip in SKIP_TYPES:
                stats["skipped"] += 1
                continue

            ticker = _parse_ticker(str(produto))
            if not ticker:
                stats["skipped"] += 1
                continue

            # Nome limpo do ativo (remove o ticker do início)
            parts = str(produto).split(" - ", 1)
            nome = parts[1].strip() if len(parts) > 1 else ticker

            qtd = _to_float(qtd_raw)
            preco = _to_float(preco_raw)
            valor = _to_float(valor_raw)
            tx_date = _parse_date(data)
            ext_id = _make_external_id(str(data), mov_clean, str(produto), entrada_lower, qtd_raw, valor_raw)

            asset = _get_or_create_asset(db, ticker, nome)

            # ── RENDA (dividendos, JCP, rendimentos) ──────────────────────────
            if mov_lower in INCOME_TYPES:
                if valor is None or valor <= 0:
                    stats["skipped"] += 1
                    continue

                existing = db.query(Income).filter_by(
                    account_id=account.id, asset_id=asset.id,
                    date=tx_date, type=INCOME_TYPES[mov_lower], amount=valor
                ).first()
                if existing:
                    stats["duplicates"] += 1
                    continue

                try:
                    sp = db.begin_nested()
                    income = Income(
                        account_id=account.id,
                        asset_id=asset.id,
                        amount=valor,
                        currency="BRL",
                        date=tx_date,
                        type=INCOME_TYPES[mov_lower],
                    )
                    db.add(income)
                    db.flush()
                    sp.commit()
                    stats["incomes"] += 1
                except Exception:
                    sp.rollback()
                    stats["duplicates"] += 1
                continue

            # ── TRANSAÇÕES (compra/venda) ──────────────────────────────────────
            chave = f"{mov_lower}_{entrada_lower}"
            tx_type = TRANSACTION_TYPES.get(chave) or TRANSACTION_TYPES.get(mov_lower)

            if tx_type is None:
                stats["skipped"] += 1
                continue

            if qtd is None or qtd <= 0:
                stats["skipped"] += 1
                continue

            # Preço e total
            if preco is None and valor is not None and qtd > 0:
                preco = round(valor / qtd, 6)
            if valor is None and preco is not None:
                valor = round(preco * qtd, 2)
            if preco is None:
                preco = 0.0
            if valor is None:
                valor = 0.0

            # Deduplicação por external_id
            existing_tx = db.query(Transaction).filter_by(external_id=ext_id).first()
            if existing_tx:
                stats["duplicates"] += 1
                continue

            try:
                sp = db.begin_nested()
                tx = Transaction(
                    account_id=account.id,
                    asset_id=asset.id,
                    type=tx_type,
                    quantity=qtd,
                    price=preco,
                    total=valor,
                    currency="BRL",
                    date=tx_date,
                    external_id=ext_id,
                )
                db.add(tx)
                db.flush()
                sp.commit()
                stats["transactions"] += 1
            except Exception:
                sp.rollback()
                stats["duplicates"] += 1

        except Exception as e:
            stats["errors"].append(f"Linha {i + 1}: {e}")

    db.commit()
    return stats
