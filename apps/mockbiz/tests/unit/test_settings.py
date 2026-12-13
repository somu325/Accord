import pytest

from mockbiz.config import Settings
from mockbiz.repositories.firestore.client import firestore_client


def test_production_disables_fault_injection_and_demo_seeding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACCORD_ENV", "prod")
    monkeypatch.setenv("MOCKBIZ_FAULTS_ENABLED", "true")
    monkeypatch.setenv("SEED_ON_STARTUP", "true")

    settings = Settings()

    assert settings.accord_env == "prod"
    assert not settings.mockbiz_faults_enabled
    assert not settings.seed_on_startup


def test_dev_allows_fault_injection_and_seeding() -> None:
    settings = Settings(accord_env="dev", mockbiz_faults_enabled=True, seed_on_startup=True)

    assert settings.mockbiz_faults_enabled
    assert settings.seed_on_startup


def test_firestore_client_targets_the_configured_named_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Emulator routing gives anonymous credentials, so no real GCP access is needed.
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8080")
    settings = Settings(google_cloud_project="accord-prod", firestore_database="mockbiz")

    client = firestore_client(settings)

    assert client.project == "accord-prod"
    assert client._database_string == "projects/accord-prod/databases/mockbiz"
