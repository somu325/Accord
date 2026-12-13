"""Organization setup: people (admins), clients and jobs (admins and supervisors).

The organization is always the signed-in person's own; nothing here takes a tenant.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ...auth import CurrentUser, Permission, require
from ...domain.models import User
from ...off_loop import off_loop
from ...services.org_service import (
    ClientsPayload,
    ClientSummary,
    JobRow,
    JobsPayload,
    NewClient,
    NewJob,
    NewPerson,
    OrgService,
    OrgSummary,
    PeoplePayload,
    PersonUpdate,
    PriceListPayload,
)
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/org", tags=["organization"])

Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_JOBS))]
Admin = Annotated[CurrentUser, Depends(require(Permission.MANAGE_PEOPLE))]


def _service(request: Request) -> OrgService:
    service: OrgService = request.app.state.org_service
    return service


@router.get("", operation_id="org_summary", response_model=ApiResponse[OrgSummary])
async def org_summary(request: Request, current_user: Manager) -> JSONResponse:
    return ok(await off_loop(_service(request).summary(current_user)))


@router.get("/people", operation_id="list_people", response_model=ApiResponse[PeoplePayload])
def list_people(request: Request, current_user: Manager) -> JSONResponse:
    return ok(_service(request).list_people(current_user))


@router.post("/people", operation_id="add_person", response_model=ApiResponse[User])
async def add_person(payload: NewPerson, request: Request, current_user: Admin) -> JSONResponse:
    return ok(await off_loop(_service(request).add_person(current_user, payload)), status=201)


@router.patch("/people/{user_id}", operation_id="update_person", response_model=ApiResponse[User])
async def update_person(
    user_id: str, payload: PersonUpdate, request: Request, current_user: Admin
) -> JSONResponse:
    return ok(await off_loop(_service(request).update_person(current_user, user_id, payload)))


@router.post("/sample-team", operation_id="add_sample_team", response_model=ApiResponse[OrgSummary])
async def add_sample_team(request: Request, current_user: Admin) -> JSONResponse:
    """One tap: a ready team, client and job, so a new organization can try Accord at once."""
    return ok(await off_loop(_service(request).add_sample_team(current_user)))


@router.get("/clients", operation_id="list_clients", response_model=ApiResponse[ClientsPayload])
def list_clients(request: Request, current_user: Manager) -> JSONResponse:
    return ok(_service(request).list_clients(current_user))


@router.post("/clients", operation_id="add_client", response_model=ApiResponse[ClientSummary])
def add_client(payload: NewClient, request: Request, current_user: Manager) -> JSONResponse:
    return ok(_service(request).add_client(current_user, payload), status=201)


@router.get("/jobs", operation_id="list_org_jobs", response_model=ApiResponse[JobsPayload])
async def list_org_jobs(request: Request, current_user: Manager) -> JSONResponse:
    return ok(await off_loop(_service(request).list_jobs(current_user)))


@router.post("/jobs", operation_id="add_job", response_model=ApiResponse[JobRow])
async def add_job(payload: NewJob, request: Request, current_user: Manager) -> JSONResponse:
    return ok(await off_loop(_service(request).add_job(current_user, payload)), status=201)


@router.get("/price-list", operation_id="price_list", response_model=ApiResponse[PriceListPayload])
def price_list(request: Request, current_user: Manager) -> JSONResponse:
    return ok(_service(request).price_list(current_user))
