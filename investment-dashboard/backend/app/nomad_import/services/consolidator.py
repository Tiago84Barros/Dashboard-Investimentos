from __future__ import annotations

import pandas as pd

from app.nomad_import.models.trade import TradeRecord


class TradeConsolidator:
    GROUP_KEYS = ["trade_date", "symbol", "action", "price"]

    def consolidate(self, trades: list[TradeRecord]) -> pd.DataFrame:
        if not trades:
            return pd.DataFrame(columns=["trade_date", "symbol", "action", "quantity", "price", "net_amount"])

        df = pd.DataFrame([t.to_dict() for t in trades])
        grouped = (
            df.groupby(self.GROUP_KEYS, as_index=False)
            .agg(
                settle_date=("settle_date", "first"),
                quantity=("quantity", "sum"),
                gross_amount=("gross_amount", "sum"),
                net_amount=("net_amount", "sum"),
                capacity=("capacity", "first"),
            )
            .sort_values(["trade_date", "symbol", "action"])
        )
        return grouped
