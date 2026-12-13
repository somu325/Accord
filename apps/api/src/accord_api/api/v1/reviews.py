from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from ...auth import CurrentUser, Permission, require
from ...domain.models import SpecialistCase, SpecialistStatus
from ...services.review_service import ReviewDecisionPayload, ReviewDetail, ReviewService
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


class CreateReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str
    revision: PositiveInt
    topic: str
    question: str


class ReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["accepted", "rejected", "more_info"]
    recommendation: str
    conditions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class ReviewListPayload(BaseModel):
    reviews: list[SpecialistCase]


@router.post("", operation_id="create_review", response_model=ApiResponse[ReviewDetail])
def create_review(
    payload: CreateReviewRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.REQUEST_REVIEW_APPROVAL))],
) -> JSONResponse:
    service: ReviewService = request.app.state.review_service
    detail = service.create_review(
        current_user,
        change_id=payload.change_id,
        revision=payload.revision,
        topic=payload.topic,
        question=payload.question,
    )
    return ok(detail, status=201)


@router.get("", operation_id="list_reviews", response_model=ApiResponse[ReviewListPayload])
def list_reviews(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_REVIEWS))],
    status: Annotated[SpecialistStatus | None, Query()] = None,
) -> JSONResponse:
    service: ReviewService = request.app.state.review_service
    cases = service.list_reviews(current_user, status=status)
    return ok(ReviewListPayload(reviews=cases))


@router.get("/{case_id}", operation_id="get_review", response_model=ApiResponse[ReviewDetail])
def get_review(
    case_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.READ_REVIEWS))],
) -> JSONResponse:
    service: ReviewService = request.app.state.review_service
    detail = service.get_review(current_user, case_id)
    return ok(detail)


@router.post(
    "/{case_id}/decision",
    operation_id="decide_review",
    response_model=ApiResponse[ReviewDecisionPayload],
)
def decide_review(
    case_id: str,
    payload: ReviewDecisionRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.DECIDE_REVIEW))],
) -> JSONResponse:
    service: ReviewService = request.app.state.review_service
    result = service.decide_review(
        current_user,
        case_id=case_id,
        status=payload.status,
        recommendation=payload.recommendation,
        conditions=payload.conditions,
        evidence_refs=payload.evidence_refs,
    )
    return ok(result)
