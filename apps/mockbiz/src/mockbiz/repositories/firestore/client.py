from uuid import uuid4

from google.cloud.firestore import Client

from ...config import Settings


def firestore_client(settings: Settings) -> Client:
    """Use the SDK's emulator routing when FIRESTORE_EMULATOR_HOST is set."""
    return Client(project=settings.google_cloud_project, database=settings.firestore_database)


def check_firestore(client: Client) -> None:
    probe = client.collection("_health").document(uuid4().hex)
    value = {"probe": probe.id}
    try:
        probe.set(value, retry=None, timeout=2)
        if probe.get(retry=None, timeout=2).to_dict() != value:
            raise RuntimeError("Firestore readiness probe returned unexpected data")
    finally:
        probe.delete(retry=None, timeout=2)
