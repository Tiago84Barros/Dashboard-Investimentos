from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.db.models import (  # noqa: E402,F401
    Account,
    Asset,
    Benchmark,
    ImportJob,
    Income,
    Institution,
    PositionSnapshot,
    SyncLog,
    Transaction,
)