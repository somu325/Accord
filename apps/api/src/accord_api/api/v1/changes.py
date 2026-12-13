from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StrictInt

from ...auth import CurrentUser, Permission, require
from ...domain.models import (
    Change,
    ChangeItem,
    ChangeSlots,
    ChangeState,
    ChangeType,
    RevisionReason,
    Slot,
    SlotSource,
    SlotStatus,
    Substitution,
)
from ...domain.quantities import Quantity, Unit
from ...off_loop import off_loop
from ...services.change_service import ChangeDetail, ChangeService
from ...services.evaluation_service import (
    EvaluatePayload,
    EvaluationService,
    SelectOptionPayload,
)
from ...services.execution_service import ExecutionResultPayload, ExecutionService
from ...services.reconciliation_service import ReconcilePayload, ReconciliationService
from ...services.timeline_service import TimelinePayload, TimelineService
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/changes", tags=["changes"])


class QuantityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Annotated[StrictInt, Field(ge=0)]
    unit: Unit


class ChangeItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rate_code: str | None = None
    description: str
    quantity: QuantityInput
    asset_ids: list[str] = Field(default_factory=list)


class SubstitutionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_item: str
    to_item: str


class SlotInput[T](BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: T | None = None
    status: SlotStatus = SlotStatus.UNSET
    source: SlotSource = SlotSource.MANUAL


class ChangeSlotsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_type: SlotInput[ChangeType] = Field(default_factory=SlotInput[ChangeType])
    items: SlotInput[list[ChangeItemInput]] = Field(
        default_factory=SlotInput[list[ChangeItemInput]]
    )
    requested_date: SlotInput[date] = Field(default_factory=SlotInput[date])
    substitution: SlotInput[SubstitutionInput] = Field(default_factory=SlotInput[SubstitutionInput])
    notes: SlotInput[str] = Field(default_factory=SlotInput[str])

    def to_domain(self) -> ChangeSlots:
        items_val: list[ChangeItem] | None = None
        if self.items.value is not None:
            items_val = [
                ChangeItem(
                    rate_code=item.rate_code,
                    description=item.description,
                    quantity=Quantity(value=item.quantity.value, unit=item.quantity.unit),
                    asset_ids=list(item.asset_ids),
                )
                for item in self.items.value
            ]
        sub_val: Substitution | None = None
        if self.substitution.value is not None:
            sub_val = Substitution(
                from_item=self.substitution.value.from_item,
                to_item=self.substitution.value.to_item,
            )
        return ChangeSlots(
            change_type=Slot[ChangeType](
                value=self.change_type.value,
                status=self.change_type.status,
                source=self.change_type.source,
            ),
            items=Slot[list[ChangeItem]](
                value=items_val,
                status=self.items.status,
                source=self.items.source,
            ),
            requested_date=Slot[date](
                value=self.requested_date.value,
                status=self.requested_date.status,
                source=self.requested_date.source,
            ),
            substitution=Slot[Substitution](
                value=sub_val,
                status=self.substitution.status,
                source=self.substitution.source,
            ),
            notes=Slot[str](
                value=self.notes.value,
                status=self.notes.status,
                source=self.notes.source,
            ),
        )


class CreateChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    slots: ChangeSlotsInput


class CreateRevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_revision: PositiveInt
    slots: ChangeSlotsInput
    reason: RevisionReason = RevisionReason.CORRECTION


class EvaluateChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: PositiveInt
    user_requested_review: bool = False


class SelectOptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: PositiveInt
    option_id: str
    confirmed: bool = False


class ExecuteChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: PositiveInt
    option_id: str


class ChangeListPayload(BaseModel):
    changes: list[Change]


@router.post("", operation_id="create_change", response_model=ApiResponse[ChangeDetail])
async def create_change(
    payload: CreateChangeRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.MANAGE_CHANGE))],
) -> JSONResponse:
    service: ChangeService = request.app.state.change_service
    detail = await off_loop(
        service.create_change(current_user, job_id=payload.job_id, slots=payload.slots.to_domain())
    )
    return ok(detail, status=201)


@router.post(
    "/{change_id}/revisions",
    operation_id="create_revision",
    response_model=ApiResponse[ChangeDetail],
)
async def create_revision(
    change_id: str,
    payload: CreateRevisionRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.MANAGE_CHANGE))],
) -> JSONResponse:
    service: ChangeService = request.app.state.change_service
    detail = await off_loop(
        service.revise_change(
            current_user,
            change_id=change_id,
            base_revision=payload.base_revision,
            slots=payload.slots.to_domain(),
            reason=payload.reason,
        )
    )
    return ok(detail, status=201)


@router.post(
    "/{change_id}/evaluate",
    operation_id="evaluate_change",
    response_model=ApiResponse[EvaluatePayload],
)
async def evaluate_change(
    change_id: str,
    payload: EvaluateChangeRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.MANAGE_CHANGE))],
) -> JSONResponse:
    service: EvaluationService = request.app.state.evaluation_service
    result = await off_loop(
        service.evaluate_change(
            current_user,
            change_id=change_id,
            revision=payload.revision,
            user_requested_review=payload.user_requested_review,
        )
    )
    return ok(result)


@router.post(
    "/{change_id}/select-option",
    operation_id="select_option",
    response_model=ApiResponse[SelectOptionPayload],
)
async def select_option(
    change_id: str,
    payload: SelectOptionRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.MANAGE_CHANGE))],
) -> JSONResponse:
    service: EvaluationService = request.app.state.evaluation_service
    result = await off_loop(
        service.select_option(
            current_user,
            change_id=change_id,
            revision=payload.revision,
            option_id=payload.option_id,
            confirmed=payload.confirmed,
        )
    )
    return ok(result)


@router.post(
    "/{change_id}/execute",
    operation_id="execute_change",
    response_model=ApiResponse[ExecutionResultPayload],
)
async def execute_change(
    change_id: str,
    payload: ExecuteChangeRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.EXECUTE_CHANGE))],
) -> JSONResponse:
    service: ExecutionService = request.app.state.execution_service
    result = await off_loop(
        service.execute_change(
            current_user,
            change_id=change_id,
            revision=payload.revision,
            option_id=payload.option_id,
        )
    )
    return ok(result)


@router.post(
    "/{change_id}/resume",
    operation_id="resume_change",
    response_model=ApiResponse[ExecutionResultPayload],
)
async def resume_change(
    change_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.RESUME_CHANGE))],
) -> JSONResponse:
    service: ExecutionService = request.app.state.execution_service
    result = await off_loop(service.resume_change(current_user, change_id=change_id))
    return ok(result)


class AmendChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: ChangeSlotsInput | None = None


@router.post(
    "/{change_id}/amend",
    operation_id="amend_change",
    response_model=ApiResponse[ChangeDetail],
)
async def amend_change(
    change_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
    payload: AmendChangeRequest | None = None,
) -> JSONResponse:
    service: ChangeService = request.app.state.change_service
    domain_slots = payload.slots.to_domain() if payload and payload.slots is not None else None
    detail = await off_loop(
        service.amend_change(current_user, change_id=change_id, slots=domain_slots)
    )
    return ok(detail, status=201)


@router.post(
    "/{change_id}/reconcile",
    operation_id="reconcile_change",
    response_model=ApiResponse[ReconcilePayload],
)
async def reconcile_change(
    change_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.OPS_MANAGE))],
) -> JSONResponse:
    service: ReconciliationService = request.app.state.reconciliation_service
    result = await off_loop(service.reconcile_change(current_user, change_id))
    return ok(result)


@router.get(
    "/{change_id}/timeline",
    operation_id="get_change_timeline",
    response_model=ApiResponse[TimelinePayload],
)
async def get_change_timeline(
    change_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_TIMELINE))],
) -> JSONResponse:
    service: TimelineService = request.app.state.timeline_service
    timeline = await off_loop(service.get_timeline(current_user, change_id))
    return ok(timeline)


@router.get("", operation_id="list_changes", response_model=ApiResponse[ChangeListPayload])
async def list_changes(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_CHANGES))],
    state: Annotated[ChangeState | None, Query()] = None,
    job_id: Annotated[str | None, Query()] = None,
) -> JSONResponse:
    service: ChangeService = request.app.state.change_service
    changes = await off_loop(service.list_changes(current_user, state=state, job_id=job_id))
    return ok(ChangeListPayload(changes=changes))


@router.get("/{change_id}", operation_id="get_change", response_model=ApiResponse[ChangeDetail])
async def get_change(
    change_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_CHANGES))],
) -> JSONResponse:
    service: ChangeService = request.app.state.change_service
    detail = await off_loop(service.get_change(current_user, change_id))
    return ok(detail)
