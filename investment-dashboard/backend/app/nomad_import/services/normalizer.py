from __future__ import annotations

from app.nomad_import.models.trade import TradeRecord


class TradeNormalizer:
    def normalize(self, trades: list[TradeRecord]) -> list[TradeRecord]:
        normalized: list[TradeRecord] = []
        for trade in trades:
            symbol = trade.symbol.strip().upper()
            action = trade.action.strip().upper()
            capacity = trade.capacity.strip().upper()
            normalized.append(
                TradeRecord(
                    trade_date=trade.trade_date,
                    settle_date=trade.settle_date,
                    symbol=symbol,
                    action=action,
                    quantity=float(trade.quantity),
                    price=float(trade.price),
                    gross_amount=float(trade.gross_amount),
                    net_amount=float(trade.net_amount),
                    capacity=capacity,
                )
            )
        return normalized
