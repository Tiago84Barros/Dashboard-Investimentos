from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.nomad_import.parser.parser_nomad import NomadPDFParser
from app.nomad_import.services.consolidator import TradeConsolidator
from app.nomad_import.services.exporter import TradeExporter
from app.nomad_import.services.normalizer import TradeNormalizer
from app.nomad_import.utils.logging_utils import build_logger


class NomadImportPipeline:
    def __init__(self):
        self.logger = build_logger()
        self.parser = NomadPDFParser(self.logger)
        self.normalizer = TradeNormalizer()
        self.consolidator = TradeConsolidator()
        self.exporter = TradeExporter()

    def run(self, pdf_paths: list[str | Path]) -> tuple[pd.DataFrame, str, list[dict]]:
        self.logger.info("PDFs recebidos: %s", len(pdf_paths))
        trades = self.parser.parse_pdfs(pdf_paths)
        normalized = self.normalizer.normalize(trades)
        consolidated_df = self.consolidator.consolidate(normalized)

        output_df = consolidated_df[["trade_date", "symbol", "action", "quantity", "price", "net_amount"]].copy()
        output_json = self.exporter.to_json(output_df)
        output_list = self.exporter.to_python_list(output_df)

        self.logger.info("Operações após consolidação: %s", len(output_df))
        return output_df, output_json, output_list
