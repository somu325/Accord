from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ...auth import CurrentUser, Permission, require
from ...domain.models import Agreement
from ...services.agreement_service import AgreementDetail, AgreementService
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/agreements", tags=["agreements"])


class AgreementListPayload(BaseModel):
    agreements: list[Agreement]


@router.get("", operation_id="list_agreements", response_model=ApiResponse[AgreementListPayload])
def list_agreements(
    request: Request,
    current_user: CurrentUser = Depends(require(Permission.READ_AGREEMENTS_JOBS)),  # noqa: B008
) -> JSONResponse:
    service: AgreementService = request.app.state.agreement_service
    return ok(AgreementListPayload(agreements=service.list_agreements(current_user)))


@router.get(
    "/{agreement_id}",
    operation_id="get_agreement",
    response_model=ApiResponse[AgreementDetail],
)
def get_agreement(
    agreement_id: str,
    request: Request,
    current_user: CurrentUser = Depends(require(Permission.READ_AGREEMENTS_JOBS)),  # noqa: B008
) -> JSONResponse:
    service: AgreementService = request.app.state.agreement_service
    return ok(service.get_agreement(current_user, agreement_id))
