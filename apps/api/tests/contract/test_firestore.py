import pytest

from accord_api.config import Settings
from accord_api.repositories.firestore.client import check_firestore, firestore_client


@pytest.mark.firestore
def test_firestore_round_trip() -> None:
    settings = Settings()
    assert settings.firestore_emulator_host, "Firestore emulator is required for this test"
    check_firestore(firestore_client(settings))
