from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictInt
from starlette.concurrency import run_in_threadpool

from ...adapters.mockbiz_client import MockbizClientProtocol, MutationOutcome
from ...auth import CurrentUser, Permission, require
from ...errors import NotFoundError, PermissionDeniedError
from ...seed import seed
from ...seed.demo_tasks import seed_demo_tasks
from ...services.org_service import DEMO_TENANTS
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class TestResetPayload(BaseModel):
    status: str
    counts: dict[str, int]


class SimulateCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    completed_items: list[dict[str, JsonValue]] = Field(default_factory=list)


class SimulateInvoiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_order_id: str
    billing_item_ids: list[str] = Field(default_factory=list)
    amount_minor: StrictInt
    currency: str = "INR"


class SimulatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: str
    amount_minor: StrictInt
    currency: str = "INR"


def _require_non_prod(request: Request) -> None:
    if not request.app.state.settings.dev_login_enabled:
        raise NotFoundError("Admin non-prod endpoints are disabled in production")


@router.post(
    "/test-reset",
    operation_id="admin_test_reset",
    response_model=ApiResponse[TestResetPayload],
)
async def admin_test_reset(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.ADMIN_RESET))],
    demo_tasks: Annotated[
        bool,
        Query(description="Also put work in flight so every demo person has a task waiting."),
    ] = False,
) -> JSONResponse:
    _require_non_prod(request)
    if current_user.tenant_id not in DEMO_TENANTS:
        # Organizations people create are theirs; only the shared demo company can be reset.
        raise PermissionDeniedError(
            "Only the demo workspace can be reset",
            code="RESET_DEMO_ONLY",
            user_message="Only the demo company can be reset.",
        )
    mockbiz: MockbizClientProtocol = request.app.state.mockbiz
    await mockbiz.reset_mockbiz()
    counts = await run_in_threadpool(
        seed, request.app.state.container, request.app.state.settings, reset=True
    )
    if demo_tasks:
        state = request.app.state
        counts |= await seed_demo_tasks(
            state.container,
            state.change_service,
            state.evaluation_service,
            state.approval_service,
        )
    request.app.state.audit.record(
        current_user.audit_actor(),
        "admin.test_reset",
        details={"counts": dict(counts)},
    )
    return ok(TestResetPayload(status="ok", counts=counts))


@router.post(
    "/simulate/complete",
    operation_id="admin_simulate_complete",
    response_model=ApiResponse[MutationOutcome],
)
async def admin_simulate_complete(
    payload: SimulateCompleteRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    _require_non_prod(request)
    mockbiz: MockbizClientProtocol = request.app.state.mockbiz
    outcome = await mockbiz.complete_work_order(
        current_user.tenant_id,
        job_id=payload.job_id,
        completed_items=payload.completed_items,
        completed_at=request.app.state.clock.now().isoformat(),
        idempotency_key=f"sim-complete-{payload.job_id}-{uuid4().hex[:8]}",
    )
    return ok(outcome)


@router.post(
    "/simulate/invoice",
    operation_id="admin_simulate_invoice",
    response_model=ApiResponse[MutationOutcome],
)
async def admin_simulate_invoice(
    payload: SimulateInvoiceRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    _require_non_prod(request)
    mockbiz: MockbizClientProtocol = request.app.state.mockbiz
    outcome = await mockbiz.create_invoice(
        current_user.tenant_id,
        work_order_id=payload.work_order_id,
        billing_item_ids=payload.billing_item_ids,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        idempotency_key=f"sim-invoice-{payload.work_order_id}-{uuid4().hex[:8]}",
    )
    return ok(outcome)


@router.post(
    "/simulate/payment",
    operation_id="admin_simulate_payment",
    response_model=ApiResponse[MutationOutcome],
)
async def admin_simulate_payment(
    payload: SimulatePaymentRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    _require_non_prod(request)
    mockbiz: MockbizClientProtocol = request.app.state.mockbiz
    outcome = await mockbiz.create_payment(
        current_user.tenant_id,
        invoice_id=payload.invoice_id,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        idempotency_key=f"sim-payment-{payload.invoice_id}-{uuid4().hex[:8]}",
    )
    return ok(outcome)
