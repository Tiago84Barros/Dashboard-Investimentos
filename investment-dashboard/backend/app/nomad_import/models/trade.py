from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(slots=True)
class TradeRecord:
    trade_date: str
    settle_date: str
    symbol: str
    action: str
    quantity: float
    price: float
    gross_amount: float
    net_amount: float
    capacity: str

    def to_dict(self) -> dict:
        return asdict(self)
