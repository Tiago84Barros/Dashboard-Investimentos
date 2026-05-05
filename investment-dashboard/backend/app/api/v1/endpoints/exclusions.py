"""
Gerencia a lista de tickers excluídos manualmente da carteira ativa.
Persiste em um arquivo JSON simples no servidor.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(prefix="/exclusions", tags=["exclusions"])

# Usa variável de ambiente DATA_DIR ou fallback para o diretório do backend
_DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).parent.parent.parent.parent.parent)))
_FILE = _DATA_DIR / "excluded_tickers.json"


def _load() -> list[str]:
    if _FILE.exists():
        try:
            return json.loads(_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _save(tickers: list[str]) -> None:
    _FILE.write_text(
        json.dumps(sorted(set(t.upper().strip() for t in tickers)), indent=2),
        encoding="utf-8",
    )


@router.get("")
def get_exclusions() -> list[str]:
    """Retorna a lista de tickers excluídos manualmente."""
    return _load()


@router.post("/{ticker}")
def add_exclusion(ticker: str) -> dict:
    """Adiciona um ticker à lista de excluídos."""
    current = _load()
    t = ticker.upper().strip()
    if t not in current:
        current.append(t)
        _save(current)
    return {"excluded": sorted(current)}


@router.delete("/{ticker}")
def remove_exclusion(ticker: str) -> dict:
    """Remove um ticker da lista de excluídos (reativa na carteira)."""
    current = _load()
    t = ticker.upper().strip()
    current = [x for x in current if x != t]
    _save(current)
    return {"excluded": sorted(current)}
