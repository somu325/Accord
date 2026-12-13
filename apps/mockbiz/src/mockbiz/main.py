from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .api import (
    FaultController,
    MockbizHttpError,
    actions_router,
    admin_router,
    billing_router,
    inventory_router,
    schedule_router,
    work_orders_router,
)
from .config import Settings
from .container import build_container
from .logging import CorrelationIdMiddleware, configure_logging
from .readiness import FirestoreReadiness
from .seed import seed_on_startup


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    configure_logging(settings.log_level)
    firestore = FirestoreReadiness(settings)
    faults = FaultController()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = await run_in_threadpool(build_container, settings)
        app.state.container = container
        app.state.settings = settings
        app.state.faults = faults
        await run_in_threadpool(seed_on_startup, container, settings)
        yield

    app = FastAPI(lifespan=lifespan, title="Accord Mock Business Systems")
    app.add_middleware(CorrelationIdMiddleware)

    @app.exception_handler(MockbizHttpError)
    async def handle_mockbiz_error(_request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, MockbizHttpError):
            return exc.to_response()
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "Unexpected error."}},
        )

    app.include_router(work_orders_router)
    app.include_router(inventory_router)
    app.include_router(schedule_router)
    app.include_router(billing_router)
    app.include_router(actions_router)
    app.include_router(admin_router)

    @app.get("/health", operation_id="health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "mockbiz", "env": settings.accord_env}

    @app.get(
        "/health/ready", operation_id="readiness", responses={503: {"description": "Unavailable"}}
    )
    async def readiness(response: Response) -> dict[str, str | dict[str, str]]:
        checks = {"firestore": await firestore.check()}
        if "failed" in checks.values():
            response.status_code = 503
            return {"status": "unavailable", "checks": checks}
        return {"status": "ok", "checks": checks}

    return app


app = create_app()
