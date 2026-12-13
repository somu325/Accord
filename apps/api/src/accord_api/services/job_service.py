from pydantic import BaseModel

from ..adapters.mockbiz_client import MockbizClientProtocol, WorkOrderDTO
from ..auth import CurrentUser
from ..domain.models import Agreement, AgreementVersion, RateCard, Role
from ..errors import NotFoundError
from .agreement_service import AgreementService


class JobSummary(BaseModel):
    job: WorkOrderDTO
    agreement: Agreement | None = None


class JobDetail(BaseModel):
    job: WorkOrderDTO
    agreement: Agreement
    agreement_version: AgreementVersion
    rate_card: RateCard


class JobService:
    def __init__(self, mockbiz: MockbizClientProtocol, agreements: AgreementService) -> None:
        self._mockbiz = mockbiz
        self._agreements = agreements

    def _can_read_job(self, user: CurrentUser, job: WorkOrderDTO) -> bool:
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            return job.assigned_user_id == user.user_id
        return True

    async def list_jobs(self, user: CurrentUser) -> list[JobSummary]:
        work_orders = await self._mockbiz.list_work_orders(user.tenant_id)
        visible_agreements = {
            item.agreement_id: item for item in self._agreements.list_agreements(user)
        }
        results: list[JobSummary] = []
        for order in work_orders:
            if not self._can_read_job(user, order):
                continue
            agreement = visible_agreements.get(order.agreement_id)
            if user.has_role(Role.CUSTOMER) and agreement is None:
                continue
            results.append(JobSummary(job=order, agreement=agreement))
        return results

    async def get_job(self, user: CurrentUser, job_id: str) -> JobDetail:
        order = await self._mockbiz.get_work_order(user.tenant_id, job_id)
        if not self._can_read_job(user, order):
            raise NotFoundError(f"Job {job_id} not found")
        agreement_detail = self._agreements.get_agreement(user, order.agreement_id)
        return JobDetail(
            job=order,
            agreement=agreement_detail.agreement,
            agreement_version=agreement_detail.current_version,
            rate_card=agreement_detail.rate_card,
        )
