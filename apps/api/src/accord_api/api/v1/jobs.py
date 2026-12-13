from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ...auth import CurrentUser, Permission, require
from ...off_loop import off_loop
from ...services.job_service import JobDetail, JobService, JobSummary
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


class JobListPayload(BaseModel):
    jobs: list[JobSummary]


@router.get("", operation_id="list_jobs", response_model=ApiResponse[JobListPayload])
async def list_jobs(
    request: Request,
    current_user: CurrentUser = Depends(require(Permission.READ_AGREEMENTS_JOBS)),  # noqa: B008
) -> JSONResponse:
    service: JobService = request.app.state.job_service
    jobs = await off_loop(service.list_jobs(current_user))
    return ok(JobListPayload(jobs=jobs))


@router.get("/{job_id}", operation_id="get_job", response_model=ApiResponse[JobDetail])
async def get_job(
    job_id: str,
    request: Request,
    current_user: CurrentUser = Depends(require(Permission.READ_AGREEMENTS_JOBS)),  # noqa: B008
) -> JSONResponse:
    service: JobService = request.app.state.job_service
    detail = await off_loop(service.get_job(current_user, job_id))
    return ok(detail)
