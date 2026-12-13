from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI, Response
from starlette.concurrency import run_in_threadpool

from .adapters.google_id_token import GoogleIdTokenAuth
from .adapters.mockbiz_client import MockbizClient, MockbizClientProtocol
from .api.v1 import admin as admin_api
from .api.v1 import agreements as agreements_api
from .api.v1 import approvals as approvals_api
from .api.v1 import auth as auth_api
from .api.v1 import changes as changes_api
from .api.v1 import jobs as jobs_api
from .api.v1 import ledger as ledger_api
from .api.v1 import me as me_api
from .api.v1 import ops as ops_api
from .api.v1 import org as org_api
from .api.v1 import reviews as reviews_api
from .api.v1 import voice as voice_api
from .config import Settings
from .container import build_container
from .domain.clock import AnchoredClock, Clock, SystemClock
from .domain.ids import IdFactory, UlidIdFactory
from .errors import register_error_handlers
from .logging import CorrelationIdMiddleware, configure_logging
from .readiness import FirestoreReadiness
from .seed import seed_on_startup
from .services.agreement_service import AgreementService
from .services.approval_service import ApprovalService
from .services.audit_service import AuditService
from .services.change_service import ChangeService
from .services.evaluation_service import EvaluationService
from .services.execution_service import ExecutionService
from .services.job_service import JobService
from .services.ops_service import OpsService
from .services.org_service import OrgService
from .services.reconciliation_service import ReconciliationService
from .services.review_service import ReviewService
from .services.timeline_service import TimelineService
from .services.voice_session_service import VoiceSessionService
from .voice.bridge import VoiceBridge
from .voice.providers import FakeLiveProvider, GeminiLiveProvider, LiveProvider
from .voice.providers.gemini_live import ClientFactory, api_key_client, vertex_client
from .voice.tools import VoiceToolRegistry


def gemini_client_factory(settings: Settings) -> ClientFactory:
    if settings.gemini_backend == "vertex":
        return partial(
            vertex_client, settings.google_cloud_project, settings.gemini_vertex_location
        )
    return partial(api_key_client, settings.gemini_api_key.get_secret_value())


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    ids: IdFactory | None = None,
    mockbiz: MockbizClientProtocol | None = None,
    live_provider: LiveProvider | None = None,
) -> FastAPI:
    settings = settings if settings is not None else Settings()
    runtime_clock: Clock
    if clock is not None:
        runtime_clock = clock
    elif settings.demo_clock_anchor is not None and settings.accord_env != "prod":
        runtime_clock = AnchoredClock(settings.demo_clock_anchor)
    else:
        runtime_clock = SystemClock()
    runtime_ids: IdFactory = ids if ids is not None else UlidIdFactory()
    runtime_mockbiz: MockbizClientProtocol
    if mockbiz is not None:
        runtime_mockbiz = mockbiz
    else:
        mockbiz_auth = (
            GoogleIdTokenAuth(settings.mockbiz_url)
            if settings.mockbiz_auth == "google_id_token"
            else None
        )
        runtime_mockbiz = MockbizClient(settings.mockbiz_url, auth=mockbiz_auth)
    runtime_provider: LiveProvider
    if live_provider is not None:
        runtime_provider = live_provider
    elif settings.gemini_mode == "live":
        runtime_provider = GeminiLiveProvider(
            model=settings.gemini_live_model,
            client_factory=gemini_client_factory(settings),
        )
    else:
        runtime_provider = FakeLiveProvider()

    configure_logging(settings.log_level)
    firestore = FirestoreReadiness(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = await run_in_threadpool(build_container, settings)
        await run_in_threadpool(seed_on_startup, container, settings)

        audit_service = AuditService(container.audit_events, runtime_clock, runtime_ids)
        agreement_service = AgreementService(
            container.agreements,
            container.agreement_versions,
            container.rate_cards,
        )
        job_service = JobService(runtime_mockbiz, agreement_service)
        change_service = ChangeService(
            changes=container.changes,
            revisions=container.change_revisions,
            options=container.options,
            reviews=container.reviews,
            approvals=container.approvals,
            agreement_versions=container.agreement_versions,
            rate_cards=container.rate_cards,
            jobs=job_service,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
        )
        evaluation_service = EvaluationService(
            changes=container.changes,
            revisions=container.change_revisions,
            options=container.options,
            reviews=container.reviews,
            agreement_versions=container.agreement_versions,
            rate_cards=container.rate_cards,
            policies=container.policies,
            knowledge=container.knowledge,
            mockbiz=runtime_mockbiz,
            jobs=job_service,
            audit=audit_service,
            clock=runtime_clock,
        )
        review_service = ReviewService(
            reviews=container.reviews,
            changes=container.changes,
            revisions=container.change_revisions,
            options=container.options,
            agreement_versions=container.agreement_versions,
            rate_cards=container.rate_cards,
            policies=container.policies,
            knowledge=container.knowledge,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
        )
        evaluation_service.set_review_opener(review_service)
        approval_service = ApprovalService(
            approvals=container.approvals,
            changes=container.changes,
            revisions=container.change_revisions,
            options=container.options,
            reviews=container.reviews,
            agreements=container.agreements,
            agreement_versions=container.agreement_versions,
            rate_cards=container.rate_cards,
            policies=container.policies,
            knowledge=container.knowledge,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
            settings=settings,
        )
        execution_service = ExecutionService(
            changes=container.changes,
            revisions=container.change_revisions,
            options=container.options,
            reviews=container.reviews,
            approvals=container.approvals,
            execution_actions=container.execution_actions,
            agreements=container.agreements,
            agreement_versions=container.agreement_versions,
            rate_cards=container.rate_cards,
            policies=container.policies,
            knowledge=container.knowledge,
            mockbiz=runtime_mockbiz,
            jobs=job_service,
            approval_service=approval_service,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
        )
        timeline_service = TimelineService(
            changes=container.changes,
            audit_events=container.audit_events,
            execution_actions=container.execution_actions,
            jobs=job_service,
        )
        reconciliation_service = ReconciliationService(
            changes=container.changes,
            options=container.options,
            ledger=container.ledger,
            mockbiz=runtime_mockbiz,
            audit=audit_service,
        )
        ops_service = OpsService(
            changes=container.changes,
            reviews=container.reviews,
            approvals=container.approvals,
            execution_actions=container.execution_actions,
            ledger=container.ledger,
            audit_events=container.audit_events,
            voice_sessions=container.voice_sessions,
            mockbiz=runtime_mockbiz,
            clock=runtime_clock,
            options=container.options,
        )
        voice_session_service = VoiceSessionService(
            voice_sessions=container.voice_sessions,
            users=container.users,
            jobs=job_service,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
            settings=settings,
        )
        voice_registry = VoiceToolRegistry(
            jobs=job_service,
            agreements=agreement_service,
            changes=change_service,
            evaluations=evaluation_service,
            reviews=review_service,
            approvals=approval_service,
            executions=execution_service,
        )
        voice_bridge = VoiceBridge(
            provider=runtime_provider,
            registry=voice_registry,
            audit=audit_service,
            clock=runtime_clock,
        )

        app.state.settings = settings
        app.state.clock = runtime_clock
        app.state.ids = runtime_ids
        app.state.mockbiz = runtime_mockbiz
        app.state.container = container
        app.state.audit = audit_service
        app.state.agreement_service = agreement_service
        app.state.job_service = job_service
        app.state.change_service = change_service
        app.state.evaluation_service = evaluation_service
        app.state.review_service = review_service
        app.state.approval_service = approval_service
        app.state.execution_service = execution_service
        app.state.timeline_service = timeline_service
        app.state.reconciliation_service = reconciliation_service
        app.state.ops_service = ops_service
        app.state.voice_session_service = voice_session_service
        app.state.voice_registry = voice_registry
        app.state.voice_bridge = voice_bridge
        app.state.org_service = OrgService(
            container=container,
            mockbiz=runtime_mockbiz,
            audit=audit_service,
            clock=runtime_clock,
            ids=runtime_ids,
        )
        yield

    app = FastAPI(lifespan=lifespan, title="Accord API")
    app.add_middleware(CorrelationIdMiddleware)
    register_error_handlers(app)

    app.include_router(auth_api.router)
    app.include_router(me_api.router)
    app.include_router(agreements_api.router)
    app.include_router(jobs_api.router)
    app.include_router(changes_api.router)
    app.include_router(reviews_api.router)
    app.include_router(approvals_api.router)
    app.include_router(ops_api.router)
    app.include_router(ledger_api.router)
    app.include_router(admin_api.router)
    app.include_router(org_api.router)
    app.include_router(voice_api.router)

    @app.get("/health", operation_id="health")
    @app.get("/api/v1/health", operation_id="versioned_health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "api", "env": settings.accord_env}

    @app.get(
        "/health/ready", operation_id="readiness", responses={503: {"description": "Unavailable"}}
    )
    async def readiness(response: Response) -> dict[str, str | dict[str, str]]:
        checks = {"firestore": await firestore.check()}
        checks["mockbiz"] = await runtime_mockbiz.check_health()
        if "failed" in checks.values():
            response.status_code = 503
            return {"status": "unavailable", "checks": checks}
        return {"status": "ok", "checks": checks}

    return app


app = create_app()
