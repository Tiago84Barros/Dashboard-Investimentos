from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.services.b3_import_service import parse_b3_movimentacao
from app.services.b3_negociacao_service import parse_b3_negociacao
from app.services.xp_import_service import parse_xp_consolidado
from app.services.nomad_import_service import parse_nomad_pdf

router = APIRouter(prefix="/imports", tags=["imports"])


def _build_response(stats: dict) -> dict:
    return {
        "status": "ok",
        "transactions_imported": stats.get("transactions", 0),
        "incomes_imported": stats.get("incomes", 0),
        "duplicates_skipped": stats.get("duplicates", 0),
        "rows_skipped": stats.get("skipped", 0),
        "errors": stats.get("errors", [])[:20],
    }


@router.post("/b3-movimentacao")
async def import_b3_movimentacao(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    """Importa dividendos, JCP, rendimentos, bonificações e desdobramentos."""
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xlsx")
    content = await file.read()
    try:
        stats = parse_b3_movimentacao(content, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar arquivo: {e}")
    return _build_response(stats)


@router.post("/b3-negociacao")
async def import_b3_negociacao(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    """Importa compras e vendas de ações e FIIs."""
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xlsx")
    content = await file.read()
    try:
        stats = parse_b3_negociacao(content, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar arquivo: {e}")
    return _build_response(stats)


@router.post("/xp-consolidado")
async def import_xp_consolidado(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    """
    Importa o Relatório Consolidado da XP (anual ou mensal).
    Processa as abas: Posição - Ações, Empréstimos, ETF, Fundos, Renda Fixa, Tesouro Direto.
    """
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xlsx")
    content = await file.read()
    try:
        stats = parse_xp_consolidado(content, file.filename, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar arquivo: {e}")
    return {
        "status": "ok",
        "report_date": stats.get("report_date"),
        "positions_imported": stats.get("positions_imported", 0),
        "positions_replaced": stats.get("positions_replaced", 0),
        "institution": stats.get("institution", ""),
        "errors": stats.get("errors", []),
    }


@router.post("/nomad-pdf")
async def import_nomad_pdf(
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
) -> dict:
    """
    Importa um ou mais PDFs de confirmação de negociação da Nomad.
    Suporta os formatos Apex Clearing (2026+) e DriveWealth (até 2025).
    Valores em USD são convertidos para BRL via PTAX histórica do BCB.
    """
    totals = {
        "transactions_imported": 0,
        "duplicates_skipped":    0,
        "rows_skipped":          0,
        "errors":                [],
        "files_processed":       0,
        "files_failed":          0,
        "ptax_rates":            {},
    }

    for file in files:
        if not file.filename.lower().endswith(".pdf"):
            totals["errors"].append(f"{file.filename}: deve ser arquivo .pdf")
            totals["files_failed"] += 1
            continue

        content = await file.read()
        try:
            stats = parse_nomad_pdf(content, file.filename, db)
            totals["transactions_imported"] += stats.get("transactions", 0)
            totals["duplicates_skipped"]    += stats.get("duplicates",   0)
            totals["rows_skipped"]          += stats.get("skipped",      0)
            totals["errors"].extend(stats.get("errors", [])[:5])
            totals["ptax_rates"].update(stats.get("ptax_used", {}))
            totals["files_processed"] += 1
        except Exception as e:
            totals["errors"].append(f"{file.filename}: {e}")
            totals["files_failed"] += 1

    totals["errors"] = totals["errors"][:20]
    return {"status": "ok", **totals}
