from __future__ import annotations

import io
import re
from pathlib import Path

import pdfplumber

from app.nomad_import.models.trade import TradeRecord
from app.nomad_import.utils.number_parser import parse_number


OPERATION_KEYWORDS = {"buy": "BUY", "bought": "BUY", "sell": "SELL", "sold": "SELL"}
IGNORE_PATTERNS = (
    "transaction terms",
    "page ",
    "important disclosures",
    "legal",
    "disclaimer",
)
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
SYMBOL_RX = re.compile(r"^[A-Z.]{1,10}$")


class NomadPDFParser:
    def __init__(self, logger):
        self.logger = logger

    def parse_pdfs(self, pdf_paths: list[str | Path]) -> list[TradeRecord]:
        all_trades: list[TradeRecord] = []
        for path in pdf_paths:
            path = Path(path)
            self.logger.info("Processing PDF: %s", path)
            try:
                trades = self._parse_single_pdf(path)
                self.logger.info("Operations found in %s: %s", path.name, len(trades))
                all_trades.extend(trades)
            except Exception as exc:
                self.logger.exception("Failed parsing %s: %s", path, exc)
        return all_trades

    def _parse_single_pdf(self, path: Path) -> list[TradeRecord]:
        extracted_lines: list[str] = []
        with pdfplumber.open(io.BytesIO(path.read_bytes())) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    for row in table:
                        joined = " ".join((cell or "").strip() for cell in row if cell)
                        if joined:
                            extracted_lines.append(joined)
                text = page.extract_text() or ""
                extracted_lines.extend([ln.strip() for ln in text.splitlines() if ln.strip()])

        filtered_lines = [ln for ln in extracted_lines if self._is_relevant_line(ln)]
        self.logger.info("Ignored lines in %s: %s", path.name, len(extracted_lines) - len(filtered_lines))

        current_action = "BUY"
        records: list[TradeRecord] = []
        for line in filtered_lines:
            lower = line.lower()
            for k, v in OPERATION_KEYWORDS.items():
                if f"you {k}" in lower or f" {k} " in lower:
                    current_action = v

            parsed = self._try_parse_trade_line(line=line, action=current_action)
            if parsed:
                records.append(parsed)
        return records

    def _is_relevant_line(self, line: str) -> bool:
        low = line.lower()
        if any(pattern in low for pattern in IGNORE_PATTERNS):
            return False
        has_date = bool(DATE_RX.search(line))
        has_digits = any(ch.isdigit() for ch in line)
        return has_date and has_digits

    def _try_parse_trade_line(self, line: str, action: str) -> TradeRecord | None:
        parts = line.split()
        if len(parts) < 8:
            return None

        date_candidates = [p for p in parts if DATE_RX.fullmatch(p)]
        if len(date_candidates) < 2:
            return None
        trade_date, settle_date = date_candidates[0], date_candidates[1]

        symbol_idx = None
        for idx, part in enumerate(parts):
            if SYMBOL_RX.fullmatch(part) and part not in {trade_date, settle_date}:
                symbol_idx = idx
                break
        if symbol_idx is None or symbol_idx + 5 >= len(parts):
            return None

        symbol = parts[symbol_idx]
        numeric = [parse_number(p) for p in parts[symbol_idx + 1 :] if any(ch.isdigit() for ch in p)]
        if len(numeric) < 4:
            return None

        quantity, price = numeric[0], numeric[1]
        gross_amount, net_amount = numeric[-2], numeric[-1]

        capacity = "UNKNOWN"
        if "agency" in line.lower():
            capacity = "AGENCY"
        elif "principal" in line.lower():
            capacity = "PRINCIPAL"

        return TradeRecord(
            trade_date=trade_date,
            settle_date=settle_date,
            symbol=symbol,
            action=action,
            quantity=quantity,
            price=price,
            gross_amount=gross_amount,
            net_amount=net_amount,
            capacity=capacity,
        )
