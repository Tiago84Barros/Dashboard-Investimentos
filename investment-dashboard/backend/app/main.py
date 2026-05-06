import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.seed import seed_institutions
from app.db.session import engine

import app.db.models  # noqa: F401 — garante que todos os modelos são registrados no metadata

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup resiliente: nunca deixa o processo crashar por falha temporária no DB.
    # Sem isso, Railway restarta 3x e depois desiste → 502 permanente.
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database schema verified/created.")
    except Exception as exc:
        logger.error("Could not create DB schema at startup (will retry on first request): %s", exc)

    try:
        seed_institutions()
        logger.info("Institutions seeded.")
    except Exception as exc:
        logger.error("Could not seed institutions at startup: %s", exc)

    yield


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.APP_DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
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
