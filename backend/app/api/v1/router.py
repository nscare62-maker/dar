"""API v1 router aggregating all GRIDGUARD AI domain endpoints."""

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    analytics,
    anomalies,
    auth,
    consumers,
    dashboard,
    inspections,
    iot,
    meters,
    readings,
    reports,
    settings,
    simulation,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(consumers.router)
api_router.include_router(meters.router)
api_router.include_router(readings.router)
api_router.include_router(anomalies.router)
api_router.include_router(alerts.router)
api_router.include_router(analytics.router)
api_router.include_router(reports.router)
api_router.include_router(inspections.router)
api_router.include_router(iot.router)
api_router.include_router(simulation.router)
api_router.include_router(settings.router)
