from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, JsonValue
from starlette.concurrency import run_in_threadpool

from ..seed import seed
from .deps import MockbizHttpError, require_internal_caller
from .idempotency import FaultRule

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_internal_caller)],
)


class FaultListResponse(BaseModel):
    faults: list[dict[str, JsonValue]]


class ResetResponse(BaseModel):
    status: str
    counts: dict[str, int]


def _require_faults_enabled(request: Request) -> None:
    if not request.app.state.settings.faults_enabled:
        raise MockbizHttpError(404, "NOT_FOUND", "Admin endpoints are disabled.")


@router.post("/faults", operation_id="add_fault", response_model=FaultListResponse)
async def add_fault(rule: FaultRule, request: Request) -> FaultListResponse:
    _require_faults_enabled(request)
    request.app.state.faults.add(rule)
    return FaultListResponse(faults=request.app.state.faults.list_rules())


@router.delete("/faults", operation_id="clear_faults", response_model=FaultListResponse)
async def clear_faults(request: Request) -> FaultListResponse:
    _require_faults_enabled(request)
    request.app.state.faults.clear()
    return FaultListResponse(faults=[])


@router.post("/reset", operation_id="reset_mockbiz", response_model=ResetResponse)
async def reset_mockbiz(request: Request) -> ResetResponse:
    _require_faults_enabled(request)
    request.app.state.faults.clear()
    counts = await run_in_threadpool(
        seed, request.app.state.container, request.app.state.settings, reset=True
    )
    return ResetResponse(status="ok", counts=counts)
