from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.institution import Institution
from app.db.models.transaction import Transaction
from app.db.session import SessionLocal


def seed():
    db: Session = SessionLocal()

    xp = db.query(Institution).filter_by(code="XP").first()
    if not xp:
        raise RuntimeError("Institution XP não encontrada. Rode primeiro o seed de institutions.")

    account = db.query(Account).filter_by(name="Conta XP Principal").first()
    if not account:
        account = Account(
            institution_id=xp.id,
            name="Conta XP Principal",
            type="brokerage",
            currency="BRL",
        )
        db.add(account)
        db.commit()
        db.refresh(account)

    assets_data = [
        {"ticker": "PETR4", "name": "Petrobras PN", "type": "stock", "currency": "BRL", "country": "BR"},
        {"ticker": "KNRI11", "name": "Kinea Renda Imobiliária", "type": "fii", "currency": "BRL", "country": "BR"},
        {"ticker": "IVVB11", "name": "iShares S&P 500", "type": "etf", "currency": "BRL", "country": "BR"},
    ]

    asset_map = {}
    for item in assets_data:
        asset = db.query(Asset).filter_by(ticker=item["ticker"]).first()
        if not asset:
            asset = Asset(**item)
            db.add(asset)
            db.commit()
            db.refresh(asset)
        asset_map[item["ticker"]] = asset

    transactions_data = [
        {
            "account_id": account.id,
            "asset_id": asset_map["PETR4"].id,
            "type": "buy",
            "quantity": 100,
            "price": 32.50,
            "total": 3250.00,
            "currency": "BRL",
            "date": datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc),
            "external_id": "seed-petr4-buy-001",
        },
        {
            "account_id": account.id,
            "asset_id": asset_map["KNRI11"].id,
            "type": "buy",
            "quantity": 20,
            "price": 148.20,
            "total": 2964.00,
            "currency": "BRL",
            "date": datetime(2026, 4, 2, 10, 0, tzinfo=timezone.utc),
            "external_id": "seed-knri11-buy-001",
        },
        {
            "account_id": account.id,
            "asset_id": asset_map["IVVB11"].id,
            "type": "buy",
            "quantity": 10,
            "price": 315.40,
            "total": 3154.00,
            "currency": "BRL",
            "date": datetime(2026, 4, 3, 10, 0, tzinfo=timezone.utc),
            "external_id": "seed-ivvb11-buy-001",
        },
        {
            "account_id": account.id,
            "asset_id": asset_map["PETR4"].id,
            "type": "sell",
            "quantity": 10,
            "price": 35.00,
            "total": 350.00,
            "currency": "BRL",
            "date": datetime(2026, 4, 4, 10, 0, tzinfo=timezone.utc),
            "external_id": "seed-petr4-sell-001",
        },
    ]

    for item in transactions_data:
        exists = db.query(Transaction).filter_by(external_id=item["external_id"]).first()
        if not exists:
            db.add(Transaction(**item))

    db.commit()
    db.close()


if __name__ == "__main__":
    seed()