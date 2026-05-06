from __future__ import annotations

import os
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8081/api/v1")

# ── Timeout ────────────────────────────────────────────────────────────────────
# connect: tempo para abrir conexão TCP
# read:    tempo para receber resposta (Railway cold-start pode levar 25-30 s)
_TIMEOUT = (6, 45)

# ── Session com retry automático ───────────────────────────────────────────────
# Railway retorna 502 imediatamente enquanto o processo ainda está iniciando.
# 6 tentativas com backoff 2x cobrem até ~60 s de cold-start:
#   tentativa 1 → wait 2s → tentativa 2 → wait 4s → tentativa 3 → wait 8s →
#   tentativa 4 → wait 16s → tentativa 5 → wait 32s → tentativa 6
# (total de backoff acumulado ≈ 62 s)
_retry = Retry(
    total=6,
    backoff_factor=2,
    status_forcelist=[502, 503, 504],
    allowed_methods=["GET", "POST", "DELETE"],
    raise_on_status=False,
)
_adapter = HTTPAdapter(max_retries=_retry)
_session = requests.Session()
_session.mount("http://",  _adapter)
_session.mount("https://", _adapter)


def _get(path: str) -> list | dict:
    resp = _session.get(f"{API_BASE}{path}", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _post(path: str, payload: dict) -> dict:
    resp = _session.post(f"{API_BASE}{path}", json=payload, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _delete(path: str) -> None:
    resp = _session.delete(f"{API_BASE}{path}", timeout=_TIMEOUT)
    resp.raise_for_status()


def get_portfolio() -> list[dict]:
    return _get("/portfolio")


def get_snapshots() -> list[dict]:
    return _get("/portfolio/snapshots")


def get_live_prices() -> dict:
    """Cotações via backend (fallback — prefira chamar Yahoo Finance direto no frontend)."""
    try:
        return _get("/portfolio/live-prices")
    except Exception:
        return {}


def get_institutions() -> list[dict]:
    return _get("/institutions")


def get_accounts(institution_id: Optional[int] = None) -> list[dict]:
    path = "/accounts"
    if institution_id:
        path += f"?institution_id={institution_id}"
    return _get(path)


def get_assets() -> list[dict]:
    return _get("/assets")


def get_transactions(account_id: Optional[int] = None, asset_id: Optional[int] = None) -> list[dict]:
    params = []
    if account_id:
        params.append(f"account_id={account_id}")
    if asset_id:
        params.append(f"asset_id={asset_id}")
    path = "/transactions" + ("?" + "&".join(params) if params else "")
    return _get(path)


def get_incomes(account_id: Optional[int] = None) -> list[dict]:
    path = "/incomes"
    if account_id:
        path += f"?account_id={account_id}"
    return _get(path)


def create_transaction(payload: dict) -> dict:
    return _post("/transactions", payload)


def create_income(payload: dict) -> dict:
    return _post("/incomes", payload)


def create_account(payload: dict) -> dict:
    return _post("/accounts", payload)


def create_asset(payload: dict) -> dict:
    return _post("/assets", payload)
