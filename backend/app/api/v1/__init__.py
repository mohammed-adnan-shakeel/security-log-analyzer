from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    auth,
    dashboard,
    events,
    health,
    ingestion,
    organizations,
    rules,
)
from app.api.v1.sources import collector_router, router as sources_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(sources_router)
api_router.include_router(collector_router)
api_router.include_router(ingestion.router)
api_router.include_router(events.router)
api_router.include_router(alerts.router)
api_router.include_router(rules.router)
api_router.include_router(dashboard.router)