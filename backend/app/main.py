"""GRIDGUARD AI FastAPI entrypoint with lifespan simulation worker, CORS, and rate limiting."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import logger
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.database import AsyncSessionLocal, init_db
from app.db.seed import bootstrap_application_data
from app.simulation.engine import get_or_create_sim_settings, run_simulation_tick


async def _simulation_background_worker(stop_event: asyncio.Event):
    """Periodically advances Simulation Mode ONLY when operating_mode == 'simulation' and auto_generate is True."""
    while not stop_event.is_set():
        interval = 5
        try:
            async with AsyncSessionLocal() as db:
                sim_settings = await get_or_create_sim_settings(db)
                interval = max(2, int(sim_settings.interval_seconds))
                if sim_settings.operating_mode == "simulation" and sim_settings.auto_generate:
                    await run_simulation_tick(db)
        except Exception as exc:
            logger.error("Simulation background worker error", extra={"extra_data": {"error": str(exc)}})

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


def create_app(*, enable_background_worker: bool = True, enable_rate_limit: bool = True) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await init_db()
        async with AsyncSessionLocal() as db:
            await bootstrap_application_data(db)
        stop_event = asyncio.Event()
        worker_task = None
        if enable_background_worker:
            worker_task = asyncio.create_task(_simulation_background_worker(stop_event))
        logger.info("GRIDGUARD AI backend started", extra={"extra_data": {"env": settings.APP_ENV}})
        yield
        stop_event.set()
        if worker_task:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass

    app = FastAPI(
        title="GRIDGUARD AI API",
        version="1.0.0",
        description="Intelligent Electricity Theft and Abnormal Usage Monitor API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Device-ID", "X-Device-Key"],
    )
    app.add_middleware(SlidingWindowRateLimiter, enabled=enable_rate_limit)

    @app.exception_handler(Exception)
    async def safe_global_exception_handler(request: Request, exc: Exception):
        logger.error("Unhandled server exception", extra={"extra_data": {"path": request.url.path, "error": str(exc)}})
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    @app.get("/health", tags=["System"])
    async def health():
        return {"status": "ok", "service": "GRIDGUARD AI"}

    app.include_router(api_router, prefix=settings.API_PREFIX)
    return app


app = create_app()
