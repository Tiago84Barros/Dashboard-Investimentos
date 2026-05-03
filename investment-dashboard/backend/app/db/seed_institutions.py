from sqlalchemy.orm import Session

from app.db.models.institution import Institution
from app.db.session import SessionLocal


def seed():
    db: Session = SessionLocal()

    institutions = [
        {
            "name": "XP Investimentos",
            "code": "XP",
            "country": "BR",
            "base_currency": "BRL",
        },
        {
            "name": "Rico",
            "code": "RICO",
            "country": "BR",
            "base_currency": "BRL",
        },
        {
            "name": "Clear",
            "code": "CLEAR",
            "country": "BR",
            "base_currency": "BRL",
        },
        {
            "name": "Nomad",
            "code": "NOMAD",
            "country": "US",
            "base_currency": "USD",
        },
        {
            "name": "Inter",
            "code": "INTER",
            "country": "BR",
            "base_currency": "BRL",
        },
    ]

    for inst in institutions:
        exists = db.query(Institution).filter_by(code=inst["code"]).first()
        if not exists:
            db.add(Institution(**inst))

    db.commit()
    db.close()


if __name__ == "__main__":
    seed()