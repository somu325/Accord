from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from ...auth import CurrentUser, get_current_user
from ...domain.models import User
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1", tags=["me"])


@router.get("/me", operation_id="get_me", response_model=ApiResponse[User])
def get_me(
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
) -> JSONResponse:
    return ok(current_user.user)
