import logging
from functools import cached_property

from google.auth.exceptions import GoogleAuthError
from google.cloud.exceptions import GoogleCloudError
from google.cloud.firestore import Client
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .repositories.firestore.client import check_firestore, firestore_client

logger = logging.getLogger(__name__)


class FirestoreReadiness:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @cached_property
    def client(self) -> Client:
        return firestore_client(self.settings)

    async def check(self) -> str:
        if self.settings.storage_backend == "memory":
            return "skipped"
        try:
            await run_in_threadpool(lambda: check_firestore(self.client))
        except (GoogleCloudError, GoogleAuthError, RuntimeError):
            logger.warning("Firestore readiness probe failed", exc_info=True)
            return "failed"
        return "ok"
