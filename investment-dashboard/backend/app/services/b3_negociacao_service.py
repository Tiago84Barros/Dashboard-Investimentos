"""
Parser do arquivo de Negociação exportado pelo portal da B3.
(investidor.b3.com.br → Extratos e Informativos → Negociação)

Colunas: Data do Negócio | Tipo de Movimentação | Mercado | Prazo/Vencimento
         | Instituição | Código de Negociação | Quantidade | Preço | Valor
"""
from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone

import openpyxl
from sqlalchemy.orm import Session

from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.institution import Institution
from app.db.models.transaction import Transaction


def _parse_date(raw) -> datetime:
    return datetime.strptime(str(raw).strip(), "%d/%m/%Y").replace(tzinfo=timezone.utc)


def _to_float(value) -> float:
    if value is None or str(value).strip() in ("-", "", "None"):
        return 0.0
    try:
        return float(str(value).replace(",", "."))
    except (ValueError, TypeError):
        return 0.0


def _make_external_id(data, tipo, ticker, qtd, preco, mercado) -> str:
    raw = f"neg|{data}|{tipo}|{ticker}|{qtd}|{preco}|{mercado}"
    return "b3neg-" + hashlib.md5(raw.encode()).hexdigest()[:16]


def _get_asset_type(ticker: str) -> str:
    suffix = ticker[4:].lower() if len(ticker) > 4 else ""
    if suffix in ("11", "11b", "11p"):
        return "fii"
    return "stock"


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


def _get_or_create_asset(db: Session, ticker: str) -> Asset:
    asset = db.query(Asset).filter_by(ticker=ticker).first()
    if not asset:
        asset = Asset(
            ticker=ticker,
            name=ticker,
            type=_get_asset_type(ticker),
            currency="BRL",
            country="BR",
        )
        db.add(asset)
        db.flush()
    return asset


def parse_b3_negociacao(file_bytes: bytes, db: Session) -> dict:
    """
    Processa o arquivo de Negociação da B3.
    Importa apenas compras e vendas — sem proventos.
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes))

    sheet = None
    for name in wb.sheetnames:
        if "negocia" in name.lower():
            sheet = wb[name]
            break
    if sheet is None:
        raise ValueError(f"Aba 'Negociação' não encontrada. Abas: {wb.sheetnames}")

    institution = _get_or_create_institution(db)
    account = _get_or_create_account(db, institution)

    stats = {"transactions": 0, "skipped": 0, "duplicates": 0, "errors": []}

    for i, row in enumerate(sheet.iter_rows(values_only=True)):
        if i == 0:
            continue

        try:
            data, tipo, mercado, prazo, inst, ticker, qtd_raw, preco_raw, valor_raw = row[:9]

            if not ticker or not data or not tipo:
                continue

            ticker = str(ticker).strip().upper()
            tipo_lower = str(tipo).strip().lower()

            if tipo_lower == "compra":
                tx_type = "buy"
            elif tipo_lower == "venda":
                tx_type = "sell"
            else:
                stats["skipped"] += 1
                continue

            qtd = _to_float(qtd_raw)
            preco = _to_float(preco_raw)
            valor = _to_float(valor_raw)

            if qtd <= 0:
                stats["skipped"] += 1
                continue

            if valor == 0.0 and preco > 0:
                valor = round(preco * qtd, 2)
            if preco == 0.0 and valor > 0 and qtd > 0:
                preco = round(valor / qtd, 6)

            tx_date = _parse_date(data)
            ext_id = _make_external_id(str(data), tipo_lower, ticker, qtd_raw, preco_raw, str(mercado))

            existing = db.query(Transaction).filter_by(external_id=ext_id).first()
            if existing:
                stats["duplicates"] += 1
                continue

            asset = _get_or_create_asset(db, ticker)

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
