from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from accord_api.config import Settings
from accord_api.container import Container, build_container
from accord_api.domain.models import AgreementStatus, Role, Tenant
from accord_api.main import create_app
from accord_api.seed import seed, seed_on_startup
from accord_api.seed.data import ACME, GLOBEX


@pytest.fixture(params=["memory", pytest.param("firestore", marks=pytest.mark.firestore)])
def store(request: pytest.FixtureRequest) -> Iterator[tuple[Container, Settings]]:
    settings = Settings(accord_env="test", storage_backend="memory")
    if request.param == "firestore":
        settings = Settings(
            accord_env="test",
            storage_backend="firestore",
            google_cloud_project=f"accord-seed-{uuid4().hex[:12]}",
        )
        assert settings.firestore_emulator_host, "Firestore emulator is required for this test"
    container = build_container(settings)
    yield container, settings
    if settings.storage_backend == "firestore":
        for tenant_id in (ACME, GLOBEX, "t_isolated"):
            container.storage.delete_tenant(tenant_id)


def test_seed_agreement_and_role_integrity(store: tuple[Container, Settings]) -> None:
    container, settings = store
    counts = seed(container, settings)
    assert counts == {
        "tenants": 2,
        "users": 12,
        "policies": 1,
        "rate_cards": 3,
        "agreements": 3,
        "agreement_versions": 4,
        "knowledge": 3,
        "clients": 3,
    }

    expected_agreements = {ACME: {"AGR-001", "AGR-002"}, GLOBEX: {"AGR-GLX-001"}}
    for tenant_id, agreement_ids in expected_agreements.items():
        tenant = container.tenant_profiles.get(tenant_id, tenant_id)
        assert tenant is not None
        assert (tenant.currency, tenant.time_zone) == ("INR", "Asia/Kolkata")
        agreements = container.agreements.list(tenant_id)
        assert {agreement.agreement_id for agreement in agreements} == agreement_ids
        for agreement in agreements:
            key = f"{agreement.agreement_id}:{agreement.current_version}"
            current = container.agreement_versions.get(tenant_id, key)
            assert current is not None
            assert current.status is AgreementStatus.ACTIVE
        for version in container.agreement_versions.list(tenant_id):
            rate_key = f"{version.rate_card_id}:{version.rate_card_version}"
            assert container.rate_cards.get(tenant_id, rate_key) is not None

    hvac = container.agreement_versions.get(ACME, "AGR-001:2")
    historical = container.agreement_versions.get(ACME, "AGR-001:1")
    assert hvac is not None and historical is not None
    assert historical.status is AgreementStatus.SUPERSEDED
    assert historical.effective_to == hvac.effective_from
    assert {clause.clause_id for clause in hvac.clauses} == {"C1", "C2", "C3", "C4", "C5", "C6"}
    assert len(hvac.covered_assets) == 10
    assert {asset.asset_id: asset.attributes["refrigerant"] for asset in hvac.covered_assets} == {
        f"AC-{n:02}": "R-22" if n == 7 else "R-410A" for n in range(1, 11)
    }

    expected_users = {
        ACME: {
            "u_worker_ravi": (Role.WORKER, None),
            "u_worker_lakshmi": (Role.WORKER, None),
            "u_spec_anil": (Role.SPECIALIST, None),
            "u_spec_sara": (Role.SPECIALIST, None),
            "u_appr_meera": (Role.APPROVER, 2_500_000),
            "u_appr_junior": (Role.APPROVER, 300_000),
            "u_cust_sunrise": (Role.CUSTOMER, None),
            "u_cust_greenleaf": (Role.CUSTOMER, None),
            "u_ops_priya": (Role.OPS, None),
            "u_admin": (Role.ADMIN, None),
        },
        GLOBEX: {
            "u_glx_worker": (Role.WORKER, None),
            "u_glx_approver": (Role.APPROVER, 10_000_000),
        },
    }
    for tenant_id, role_limits in expected_users.items():
        assert {
            user.user_id: (
                user.roles[0],
                user.approval_limit.amount_minor if user.approval_limit else None,
            )
            for user in container.users.list(tenant_id)
        } == role_limits

    assert container.agreements.get(ACME, "AGR-GLX-001") is None
    assert container.agreements.get(GLOBEX, "AGR-001") is None
    assert {item.structured["verdict"] for item in container.knowledge.list(ACME)} == {
        "requires_specialist",
        "prohibited",
        "compatible",
    }
    rate_card = container.rate_cards.get(ACME, "RC-HVAC:3")
    assert rate_card is not None
    assert {
        line.code: (line.price.amount_minor, line.labour_hours_per_unit, line.expedite_eligible)
        for line in rate_card.lines
    } == {"svc_extra_unit": (180_000, 90, True), "gas_topup": (250_000, 30, False)}
    policy = container.policies.get(ACME, "t_acme:1")
    assert policy is not None
    assert policy.business_approval_threshold.amount_minor == 1_000_000
    assert policy.expedite_surcharge_bp == 2_500


def test_seed_is_idempotent_and_reset_is_tenant_scoped(store: tuple[Container, Settings]) -> None:
    container, settings = store
    seed(container, settings)
    users = container.users.list(ACME)
    assert not any(seed(container, settings).values())
    assert container.users.list(ACME) == users

    user = container.users.get(ACME, "u_worker_ravi")
    assert user is not None
    revised_user = user.model_copy(update={"active": False})
    container.users.update(ACME, revised_user, expected_version=1)
    seed_on_startup(container, settings)
    assert container.users.get(ACME, user.user_id) == revised_user

    other = Tenant(
        tenant_id="t_isolated",
        name="Control",
        currency="INR",
        time_zone="Asia/Kolkata",
        active=True,
    )
    container.tenant_profiles.put(other.tenant_id, other)
    with pytest.raises(ValueError, match="ACCORD_ENV"):
        seed(container, Settings(accord_env="prod"), reset=True)
    assert container.users.get(ACME, user.user_id) == revised_user

    seed(container, settings, reset=True)
    assert container.users.get(ACME, user.user_id) == user
    assert container.users.version(ACME, user.user_id) == 1
    assert container.tenant_profiles.get(other.tenant_id, other.tenant_id) == other


@pytest.mark.parametrize("enabled", [True, False])
def test_startup_seeding_respects_settings(enabled: bool) -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory", seed_on_startup=enabled))
    with TestClient(app):
        container: Container = app.state.container
        assert (container.tenant_profiles.get(ACME, ACME) is not None) is enabled
