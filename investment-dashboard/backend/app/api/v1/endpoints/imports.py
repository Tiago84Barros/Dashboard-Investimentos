from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.services.b3_import_service import parse_b3_movimentacao
from app.services.b3_negociacao_service import parse_b3_negociacao
from app.services.xp_import_service import parse_xp_consolidado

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
