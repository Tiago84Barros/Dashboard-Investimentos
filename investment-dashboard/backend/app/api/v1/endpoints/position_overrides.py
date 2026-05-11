"""
Gerencia datas de início manual de posições (overrides de inception_date).
Persiste em um arquivo JSON simples no servidor.

Uso: quando a venda total de um ativo não está no histórico de transações,
o usuário pode definir manualmente a data a partir da qual o preço médio
e os rendimentos devem ser calculados.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter

router = APIRouter(prefix="/position-overrides", tags=["position-overrides"])

_DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).parent.parent.parent.parent.parent)))
_FILE = _DATA_DIR / "position_inception_overrides.json"


def _load() -> dict[str, str]:
    """Retorna {TICKER: 'YYYY-MM-DD'}."""
    if _FILE.exists():
        try:
            return json.loads(_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save(data: dict[str, str]) -> None:
    _FILE.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


@router.get("")
def get_overrides() -> dict[str, str]:
    """Retorna todos os overrides de data de início de posição."""
    return _load()


@router.put("/{ticker}")
def set_override(ticker: str, inception_date: str) -> dict:
    """Define ou atualiza a data de início de posição para um ticker.

    inception_date deve estar no formato YYYY-MM-DD.
    A partir desta data, preço médio e rendimentos serão recalculados.
    """
    t = ticker.upper().strip()
    # Valida formato da data
    date.fromisoformat(inception_date)
    data = _load()
    data[t] = inception_date
    _save(data)
    return {"ticker": t, "inception_date": inception_date, "overrides": data}


@router.delete("/{ticker}")
def delete_override(ticker: str) -> dict:
    """Remove o override de data de início para um ticker (volta ao automático)."""
    t = ticker.upper().strip()
    data = _load()
    data.pop(t, None)
    _save(data)
    return {"ticker": t, "removed": True, "overrides": data}
