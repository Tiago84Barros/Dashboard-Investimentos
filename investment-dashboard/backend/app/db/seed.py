from sqlalchemy.orm import Session

from app.db.models.institution import Institution
from app.db.session import SessionLocal

INSTITUTIONS = [
    {"name": "XP Investimentos", "code": "XP", "country": "BR", "base_currency": "BRL"},
    {"name": "Rico", "code": "RICO", "country": "BR", "base_currency": "BRL"},
    {"name": "Clear", "code": "CLEAR", "country": "BR", "base_currency": "BRL"},
    {"name": "Nomad", "code": "NOMAD", "country": "US", "base_currency": "USD"},
    {"name": "Inter", "code": "INTER", "country": "BR", "base_currency": "BRL"},
    {"name": "Tesouro Direto", "code": "TESOURO", "country": "BR", "base_currency": "BRL"},
]


def seed_institutions() -> None:
    db: Session = SessionLocal()
    try:
        for inst in INSTITUTIONS:
            exists = db.query(Institution).filter_by(code=inst["code"]).first()
            if not exists:
                db.add(Institution(**inst))
        db.commit()
    finally:
        db.close()
