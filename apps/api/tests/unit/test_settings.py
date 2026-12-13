import pytest
from pydantic import SecretStr, ValidationError

from accord_api.config import Settings
from accord_api.repositories.firestore.client import firestore_client


def test_production_disables_dev_login_and_demo_seeding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACCORD_ENV", "prod")
    monkeypatch.setenv("SEED_ON_STARTUP", "true")

    settings = Settings()

    assert settings.accord_env == "prod"
    assert not settings.dev_login_enabled
    assert not settings.seed_on_startup


def test_dev_allows_dev_login_and_seeding() -> None:
    settings = Settings(accord_env="dev", seed_on_startup=True)

    assert settings.dev_login_enabled
    assert settings.seed_on_startup


def test_live_gemini_with_api_key_backend_requires_a_key() -> None:
    with pytest.raises(ValidationError, match="requires GEMINI_API_KEY"):
        Settings(gemini_mode="live", gemini_api_key=SecretStr(""), gemini_live_model="a-model")


@pytest.mark.parametrize("backend", ["api_key", "vertex"])
def test_live_gemini_requires_a_model(backend: str) -> None:
    with pytest.raises(ValidationError, match="requires GEMINI_LIVE_MODEL"):
        Settings(
            gemini_mode="live",
            gemini_backend=backend,  # type: ignore[arg-type]
            gemini_api_key=SecretStr("example"),
            gemini_live_model="",
        )


def test_live_gemini_on_vertex_needs_no_api_key() -> None:
    settings = Settings(
        gemini_mode="live",
        gemini_backend="vertex",
        gemini_live_model="gemini-live-2.5-flash-native-audio",
    )

    assert settings.gemini_vertex_location == "us-central1"


def test_firestore_client_targets_the_configured_named_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Emulator routing gives anonymous credentials, so no real GCP access is needed.
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8080")
    settings = Settings(google_cloud_project="accord-prod", firestore_database="accord")

    client = firestore_client(settings)

    assert client.project == "accord-prod"
    assert client._database_string == "projects/accord-prod/databases/accord"
