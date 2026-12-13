from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ...auth import CurrentUser, Permission, require
from ...services.ops_service import (
    DemoSnapshotPayload,
    OpsExceptionsPayload,
    OpsLedgerPayload,
    OpsMetricsPayload,
    OpsService,
    OpsSummaryPayload,
)
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/ops", tags=["ops"])


@router.get("/summary", operation_id="ops_summary", response_model=ApiResponse[OpsSummaryPayload])
async def ops_summary(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: OpsService = request.app.state.ops_service
    return ok(service.get_summary(current_user))


@router.get(
    "/exceptions",
    operation_id="ops_exceptions",
    response_model=ApiResponse[OpsExceptionsPayload],
)
async def ops_exceptions(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: OpsService = request.app.state.ops_service
    return ok(service.get_exceptions(current_user))


@router.get("/ledger", operation_id="ops_ledger", response_model=ApiResponse[OpsLedgerPayload])
async def ops_ledger(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: OpsService = request.app.state.ops_service
    return ok(service.get_ledger(current_user))


@router.get("/metrics", operation_id="ops_metrics", response_model=ApiResponse[OpsMetricsPayload])
async def ops_metrics(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: OpsService = request.app.state.ops_service
    return ok(service.get_metrics(current_user))


@router.get(
    "/demo-snapshot",
    operation_id="ops_demo_snapshot",
    response_model=ApiResponse[DemoSnapshotPayload],
)
async def ops_demo_snapshot(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: OpsService = request.app.state.ops_service
    snapshot = await service.get_demo_snapshot(current_user)
    return ok(snapshot)
