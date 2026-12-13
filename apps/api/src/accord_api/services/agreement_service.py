from pydantic import BaseModel

from ..auth import CurrentUser
from ..domain.models import Agreement, AgreementVersion, RateCard, Role
from ..errors import NotFoundError
from ..repositories.interfaces import AgreementRepo, AgreementVersionRepo, RateCardRepo


class AgreementDetail(BaseModel):
    agreement: Agreement
    current_version: AgreementVersion
    rate_card: RateCard


class AgreementService:
    def __init__(
        self,
        agreements: AgreementRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
    ) -> None:
        self._agreements = agreements
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards

    def _can_read(self, user: CurrentUser, agreement: Agreement) -> bool:
        if user.has_role(Role.CUSTOMER) and len(user.roles) == 1:
            return (
                user.user.customer_id is not None and agreement.customer_id == user.user.customer_id
            )
        return True

    def list_agreements(self, user: CurrentUser) -> list[Agreement]:
        items = self._agreements.list(user.tenant_id)
        visible = [item for item in items if self._can_read(user, item)]
        return sorted(visible, key=lambda item: item.agreement_id)

    def get_agreement(self, user: CurrentUser, agreement_id: str) -> AgreementDetail:
        agreement = self._agreements.get(user.tenant_id, agreement_id)
        if agreement is None or not self._can_read(user, agreement):
            raise NotFoundError(f"Agreement {agreement_id} not found")

        version_key = f"{agreement.agreement_id}:{agreement.current_version}"
        version = self._agreement_versions.get(user.tenant_id, version_key)
        if version is None:
            raise NotFoundError(f"Agreement version {version_key} not found")

        rate_key = f"{version.rate_card_id}:{version.rate_card_version}"
        rate_card = self._rate_cards.get(user.tenant_id, rate_key)
        if rate_card is None:
            raise NotFoundError(f"Rate card {rate_key} not found")

        return AgreementDetail(agreement=agreement, current_version=version, rate_card=rate_card)
