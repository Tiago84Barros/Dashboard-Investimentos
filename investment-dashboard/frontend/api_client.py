from __future__ import annotations

import os
import time
import threading
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8081/api/v1")

# ── Session com retry para erros transitórios (não cold-start) ─────────────────
_retry = Retry(
    total=3,
    backoff_factor=1,
    status_forcelist=[429, 500, 503, 504],   # 502 tratado via wait_for_backend()
    allowed_methods=["GET", "POST", "DELETE"],
    raise_on_status=False,
)
_adapter = HTTPAdapter(max_retries=_retry)
_session = requests.Session()
_session.mount("http://",  _adapter)
_session.mount("https://", _adapter)

# Timeout normal (backend já está acordado)
_TIMEOUT = (6, 30)


# ── Warm-up proativo ──────────────────────────────────────────────────────────
# Pinga /health em background assim que o módulo é importado, para começar a
# acordar o Railway enquanto a página ainda está renderizando o layout.
def _warmup() -> None:
    try:
        requests.get(f"{API_BASE}/health", timeout=60)
    except Exception:
        pass

threading.Thread(target=_warmup, daemon=True).start()


# ── Aguarda o backend ficar disponível ────────────────────────────────────────

def wait_for_backend(max_seconds: int = 90) -> bool:
    """
    Faz ping no /health até receber 200 ou esgotar o tempo limite.
    Retorna True se o backend estiver disponível, False caso contrário.

    Uso típico nas páginas:
        ok = wait_for_backend()
        if not ok:
            st.error("Servidor indisponível. Recarregue a página.")
            st.stop()
    """
    deadline = time.time() + max_seconds
    attempt  = 0
    while time.time() < deadline:
        attempt += 1
        try:
            r = requests.get(f"{API_BASE}/health", timeout=8)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        sleep_time = min(3, remaining)
        time.sleep(sleep_time)
    return False


# ── Helpers HTTP ───────────────────────────────────────────────────────────────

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


# ── API pública ────────────────────────────────────────────────────────────────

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


def get_position_overrides() -> dict[str, str]:
    """Retorna {TICKER: 'YYYY-MM-DD'} com overrides manuais de data de início."""
    try:
        return _get("/position-overrides")
    except Exception:
        return {}


def set_position_override(ticker: str, inception_date: str) -> dict:
    """Define override de data de início para um ticker."""
    resp = _session.put(
        f"{API_BASE}/position-overrides/{ticker.upper()}",
        params={"inception_date": inception_date},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def delete_position_override(ticker: str) -> dict:
    """Remove override de data de início para um ticker."""
    resp = _session.delete(
        f"{API_BASE}/position-overrides/{ticker.upper()}",
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def get_ipca_anual() -> dict[int, float]:
    """
    Retorna {ano: ipca_acumulado_%} lido do banco (DB-first).

    O backend verifica automaticamente se os dados estão desatualizados
    (> 40 dias) e, se necessário, sincroniza com a API do BCB antes de
    responder. Em caso de falha total, retorna {}.
    """
    try:
        data = _get("/benchmarks/ipca-anual")
        # A API retorna chaves como strings; converte para int
        return {int(k): float(v) for k, v in data.items()}
    except Exception:
        return {}


def sync_ipca() -> dict:
    """Força a sincronização manual do IPCA com a API do BCB."""
    return _post("/benchmarks/sync-ipca", {})
