from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, PositiveInt

from ...auth import CurrentUser, Permission, require
from ...domain.models import ApprovalRequest, ApprovalStatus
from ...services.approval_service import (
    ApprovalDecisionPayload,
    ApprovalDetail,
    ApprovalRequestBatch,
    ApprovalService,
)
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])


class RequestApprovalsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str
    revision: PositiveInt
    option_id: str


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "clarify"]
    option_hash: str
    comment: str | None = None


class ApprovalListPayload(BaseModel):
    approvals: list[ApprovalRequest]


@router.post(
    "",
    operation_id="request_approvals",
    response_model=ApiResponse[ApprovalRequestBatch],
)
def request_approvals(
    payload: RequestApprovalsInput,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.REQUEST_REVIEW_APPROVAL))],
) -> JSONResponse:
    service: ApprovalService = request.app.state.approval_service
    batch = service.request_approvals(
        current_user,
        change_id=payload.change_id,
        revision=payload.revision,
        option_id=payload.option_id,
    )
    return ok(batch, status=201)


@router.get("", operation_id="list_approvals", response_model=ApiResponse[ApprovalListPayload])
def list_approvals(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_APPROVALS))],
    status: Annotated[ApprovalStatus | None, Query()] = None,
) -> JSONResponse:
    service: ApprovalService = request.app.state.approval_service
    items = service.list_approvals(current_user, status=status)
    return ok(ApprovalListPayload(approvals=items))


@router.get(
    "/{approval_id}",
    operation_id="get_approval",
    response_model=ApiResponse[ApprovalDetail],
)
def get_approval(
    approval_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_APPROVALS))],
) -> JSONResponse:
    service: ApprovalService = request.app.state.approval_service
    detail = service.get_approval(current_user, approval_id)
    return ok(detail)


@router.post(
    "/{approval_id}/decision",
    operation_id="decide_approval",
    response_model=ApiResponse[ApprovalDecisionPayload],
)
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.DECIDE_APPROVAL))],
) -> JSONResponse:
    service: ApprovalService = request.app.state.approval_service
    result = service.decide_approval(
        current_user,
        approval_id=approval_id,
        decision=payload.decision,
        option_hash=payload.option_hash,
        comment=payload.comment,
    )
    return ok(result)
