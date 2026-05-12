from fastapi import APIRouter

from app.api.v1.endpoints.accounts import router as accounts_router
from app.api.v1.endpoints.exclusions import router as exclusions_router
from app.api.v1.endpoints.position_overrides import router as position_overrides_router
from app.api.v1.endpoints.imports import router as imports_router
from app.api.v1.endpoints.assets import router as assets_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.incomes import router as incomes_router
from app.api.v1.endpoints.institutions import router as institutions_router
from app.api.v1.endpoints.portfolio import router as portfolio_router
from app.api.v1.endpoints.transactions import router as transactions_router
from app.api.v1.endpoints.benchmarks import router as benchmarks_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(institutions_router)
api_router.include_router(accounts_router)
api_router.include_router(assets_router)
api_router.include_router(transactions_router)
api_router.include_router(incomes_router)
api_router.include_router(imports_router)
api_router.include_router(portfolio_router)
api_router.include_router(exclusions_router)
api_router.include_router(position_overrides_router)
api_router.include_router(benchmarks_router)
