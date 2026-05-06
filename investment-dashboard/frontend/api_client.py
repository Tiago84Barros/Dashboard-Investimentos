from __future__ import annotations

import os
from typing import Optional

import requests

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8081/api/v1")

# Timeout maior para lidar com cold-start do Railway (primeiro request pode demorar 20-25s)
_TIMEOUT = 35


def _get(path: str) -> list | dict:
    resp = requests.get(f"{API_BASE}{path}", timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _post(path: str, payload: dict) -> dict:
    resp = requests.post(f"{API_BASE}{path}", json=payload, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _delete(path: str) -> None:
    resp = requests.delete(f"{API_BASE}{path}", timeout=_TIMEOUT)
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
