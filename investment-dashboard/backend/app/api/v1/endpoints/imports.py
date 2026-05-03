from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.services.b3_import_service import parse_b3_movimentacao

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/b3-movimentacao")
async def import_b3_movimentacao(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xlsx")

    content = await file.read()
    try:
        stats = parse_b3_movimentacao(content, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar arquivo: {e}")

    return {
        "status": "ok",
        "transactions_imported": stats["transactions"],
        "incomes_imported": stats["incomes"],
        "duplicates_skipped": stats["duplicates"],
        "rows_skipped": stats["skipped"],
        "errors": stats["errors"][:20],
    }
