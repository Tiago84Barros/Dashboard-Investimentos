from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


class TradeExporter:
    def to_python_list(self, df: pd.DataFrame) -> list[dict]:
        return df.to_dict(orient="records")

    def to_json(self, df: pd.DataFrame, pretty: bool = True) -> str:
        records = self.to_python_list(df)
        return json.dumps(records, ensure_ascii=False, indent=2 if pretty else None)

    def save_json(self, df: pd.DataFrame, output_file: str | Path) -> Path:
        output_file = Path(output_file)
        output_file.write_text(self.to_json(df, pretty=True), encoding="utf-8")
        return output_file
