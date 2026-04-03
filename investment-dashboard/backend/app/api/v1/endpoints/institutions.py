from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.institution import Institution
from app.db.session import SessionLocal

router = APIRouter(prefix="/institutions", tags=["institutions"])


@router.get("")
def list_institutions() -> list[dict]:
    db: Session = SessionLocal()
    try:
        rows = db.execute(select(Institution)).scalars().all()
        return [
            {
                "id": item.id,
                "name": item.name,
                "code": item.code,
                "country": item.country,
                "base_currency": item.base_currency,
            }
            for item in rows
        ]
    finally:
        db.close()