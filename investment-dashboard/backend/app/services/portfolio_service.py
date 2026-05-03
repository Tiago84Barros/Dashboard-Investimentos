from collections import defaultdict
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.models.transaction import Transaction


def build_portfolio_positions(db: Session) -> list[dict]:
    transactions = db.query(Transaction).all()

    grouped: dict[int, dict] = defaultdict(
        lambda: {
            "ticker": "",
            "asset_name": "",
            "asset_type": "",
            "currency": "",
            "country": "",
            "quantity": Decimal("0"),
            "gross_cost": Decimal("0"),
        }
    )

    for tx in transactions:
        bucket = grouped[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        bucket["asset_name"] = tx.asset.name
        bucket["asset_type"] = tx.asset.type
        bucket["currency"] = tx.asset.currency
        bucket["country"] = tx.asset.country

        qty = Decimal(str(tx.quantity))
        total = Decimal(str(tx.total))

        if tx.type == "buy":
            bucket["quantity"] += qty
            bucket["gross_cost"] += total
        elif tx.type == "sell":
            if bucket["quantity"] > 0:
                avg_before_sell = bucket["gross_cost"] / bucket["quantity"]
                bucket["gross_cost"] -= avg_before_sell * qty
            bucket["quantity"] -= qty

    result = []
    for _, item in grouped.items():
        quantity = item["quantity"]
        gross_cost = item["gross_cost"]
        avg_price = gross_cost / quantity if quantity > 0 else Decimal("0")

        result.append(
            {
                "ticker": item["ticker"],
                "asset_name": item["asset_name"],
                "asset_type": item["asset_type"],
                "currency": item["currency"],
                "country": item["country"],
                "quantity": float(round(quantity, 6)),
                "avg_price": float(round(avg_price, 6)),
                "gross_cost": float(round(gross_cost, 2)),
            }
        )

    result.sort(key=lambda x: x["ticker"])
    return result