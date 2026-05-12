"""
Endpoint para dados de benchmark (IPCA, Selic, etc.) armazenados no banco.

Estratégia DB-first:
  1. Lê a série mensal do IPCA da tabela `benchmarks` (name='ipca').
  2. Se não houver dados ou estiverem desatualizados (> STALE_DAYS dias),
     busca na API do BCB/SGS, salva no banco e retorna o resultado.
  3. /benchmarks/ipca-anual  →  { ano: ipca_acumulado_pct }
  4. /benchmarks/sync-ipca   →  dispara atualização manual (POST)
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import requests as _req
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.db.models.benchmark import Benchmark

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])

# Série BCB/SGS: 433 = IPCA mensal (% a.m.)
_BCB_URL = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados"
    "?formato=json&dataInicial=01/01/2010&dataFinal={end}"
)
_TIMEOUT    = 15          # segundos para a chamada ao BCB
_STALE_DAYS = 40          # recarrega do BCB se o último registro tiver > 40 dias


# ── helpers internos ──────────────────────────────────────────────────────────

def _fetch_ipca_from_bcb() -> list[dict]:
    """Retorna lista de {'data': 'dd/mm/yyyy', 'valor': '0.xx'} do BCB."""
    end = datetime.today().strftime("%d/%m/%Y")
    url = _BCB_URL.format(end=end)
    headers = {"User-Agent": "Mozilla/5.0 (InvestBot/1.0)"}
    r = _req.get(url, headers=headers, timeout=_TIMEOUT)
    r.raise_for_status()
    return r.json()


def _upsert_ipca(db: Session, raw: list[dict]) -> int:
    """
    Salva/atualiza registros mensais de IPCA no banco.
    Retorna o número de registros inseridos/atualizados.
    """
    count = 0
    for item in raw:
        try:
            ref_date = datetime.strptime(item["data"], "%d/%m/%Y").date()
            value = float(
                str(item["valor"]).replace(",", ".")
            )
        except (KeyError, ValueError):
            continue

        existing = (
            db.query(Benchmark)
            .filter(Benchmark.name == "ipca", Benchmark.date == ref_date)
            .first()
        )
        if existing:
            existing.value = value
        else:
            db.add(Benchmark(name="ipca", date=ref_date, value=value))
        count += 1

    db.commit()
    return count


def _load_ipca_db(db: Session) -> pd.DataFrame:
    """Carrega série mensal de IPCA do banco como DataFrame."""
    rows = (
        db.query(Benchmark.date, Benchmark.value)
        .filter(Benchmark.name == "ipca")
        .order_by(Benchmark.date.asc())
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["date", "value"])
    df = pd.DataFrame(rows, columns=["date", "value"])
    df["date"]  = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.dropna()


def _is_stale(df: pd.DataFrame) -> bool:
    """Retorna True se os dados estiverem ausentes ou mais velhos que STALE_DAYS."""
    if df.empty:
        return True
    latest: date = df["date"].max().date()
    return latest < (datetime.today().date() - timedelta(days=_STALE_DAYS))


def _accumulate_annual(df: pd.DataFrame) -> dict[int, float]:
    """Transforma série mensal em IPCA acumulado por ano (%)."""
    df = df.copy()
    df["year"] = df["date"].dt.year
    result: dict[int, float] = {}
    for year, grp in df.groupby("year"):
        factors = 1 + grp["value"].values / 100
        ipca_ac = (factors.prod() - 1) * 100
        result[int(year)] = round(float(ipca_ac), 2)
    return result


# ── endpoints ─────────────────────────────────────────────────────────────────

@router.get("/ipca-anual", summary="IPCA acumulado por ano (DB-first)")
def get_ipca_anual(db: Session = Depends(get_db)) -> dict[int, float]:
    """
    Retorna `{ano: ipca_acumulado_%}` lido do banco.

    - Se o banco estiver vazio ou desatualizado, busca na API do BCB,
      persiste no banco e retorna os dados frescos.
    - Em caso de falha total (banco vazio + BCB offline), retorna `{}`.
    """
    df = _load_ipca_db(db)

    if _is_stale(df):
        logger.info("IPCA desatualizado no banco. Buscando na API do BCB...")
        try:
            raw = _fetch_ipca_from_bcb()
            n = _upsert_ipca(db, raw)
            logger.info("IPCA sincronizado: %d registros salvos.", n)
            df = _load_ipca_db(db)
        except Exception as exc:
            logger.warning("Falha ao buscar IPCA do BCB: %s", exc)
            if df.empty:
                # banco vazio e BCB offline — retorna vazio com aviso
                return {}

    return _accumulate_annual(df)


@router.post("/sync-ipca", summary="Força atualização do IPCA via API do BCB")
def sync_ipca(db: Session = Depends(get_db)) -> dict:
    """
    Dispara manualmente a sincronização do IPCA com o BCB.
    Útil para acionar da página de Configurações/Importações.
    """
    try:
        raw = _fetch_ipca_from_bcb()
        n   = _upsert_ipca(db, raw)
        df  = _load_ipca_db(db)
        return {
            "status":   "ok",
            "records":  n,
            "latest":   str(df["date"].max().date()) if not df.empty else None,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao buscar BCB: {exc}")
