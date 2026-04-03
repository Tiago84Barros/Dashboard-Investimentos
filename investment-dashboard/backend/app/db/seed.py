from sqlalchemy import select

from app.db.models.institution import Institution
from app.db.session import SessionLocal


def seed_institutions() -> None:
    db = SessionLocal()
    try:
        exists = db.execute(
            select(Institution).where(Institution.code == "XP")
        ).scalar_one_or_none()

        if not exists:
            db.add(
                Institution(
                    name="XP Investimentos",
                    code="XP",
                    country="BR",
                    base_currency="BRL",
                )
            )
            db.commit()
    finally:
        db.close()