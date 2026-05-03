from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.seed import seed_institutions
from app.db.session import engine

from app.db.models.account import Account  # noqa: F401
from app.db.models.asset import Asset  # noqa: F401
from app.db.models.institution import Institution  # noqa: F401
from app.db.models.transaction import Transaction  # noqa: F401

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_institutions()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.APP_DEBUG,
    lifespan=lifespan,
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["root"])
def root() -> dict:
    return {
        "name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "docs": "/docs",
        "health": f"{settings.API_V1_PREFIX}/health",
    }