from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from ..repositories.models import IdempotencyRecord
from .deps import MockbizHttpError, require_internal_caller

router = APIRouter(
    prefix="/actions",
    tags=["actions"],
    dependencies=[Depends(require_internal_caller)],
)


@router.get("/{idempotency_key}", operation_id="get_action", response_model=IdempotencyRecord)
async def get_action(
    idempotency_key: str,
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
) -> IdempotencyRecord:
    container = request.app.state.container
    record: IdempotencyRecord | None = container.idempotency.get(tenant_id, idempotency_key)
    if record is None:
        raise MockbizHttpError(404, "NOT_FOUND", f"Action {idempotency_key} not found.")
    return record
