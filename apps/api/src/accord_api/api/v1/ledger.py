from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ...auth import CurrentUser, Permission, require
from ...auth.permissions import has_permission
from ...services.approval_service import ApprovalService
from ...services.change_service import ChangeService
from ...services.ops_service import OpsLedgerPayload, OpsService
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/ledger", tags=["ledger"])


@router.get("", operation_id="my_ledger", response_model=ApiResponse[OpsLedgerPayload])
async def my_ledger(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_LEDGER))],
) -> JSONResponse:
    """Money for the changes this person can see: all of them for ops and admin."""
    ops: OpsService = request.app.state.ops_service
    roles = current_user.user.roles
    only: set[str] | None = None
    if not has_permission(roles, Permission.OPS_MANAGE):
        if has_permission(roles, Permission.READ_CHANGES):
            changes: ChangeService = request.app.state.change_service
            only = {c.change_id for c in await changes.list_changes(current_user)}
        else:
            approvals: ApprovalService = request.app.state.approval_service
            only = {a.change_id for a in approvals.list_approvals(current_user)}
    return ok(ops.get_ledger(current_user, only_change_ids=only, include_unreconciled=True))
