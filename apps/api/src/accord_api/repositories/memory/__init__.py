from copy import deepcopy
from threading import Lock

from ..base import Mutation, StoredRecord


class MemoryStorage:
    def __init__(self) -> None:
        self._records: dict[tuple[str, str, str], StoredRecord] = {}
        self._lock = Lock()

    def delete_tenant(self, tenant_id: str) -> None:
        with self._lock:
            for key in [key for key in self._records if key[0] == tenant_id]:
                del self._records[key]

    def get(self, tenant_id: str, collection: str, record_id: str) -> StoredRecord | None:
        with self._lock:
            return deepcopy(self._records.get((tenant_id, collection, record_id)))

    def list(self, tenant_id: str, collection: str) -> list[StoredRecord]:
        with self._lock:
            return [
                deepcopy(record)
                for key, record in sorted(self._records.items())
                if key[:2] == (tenant_id, collection)
            ]

    def mutate(self, tenant_id: str, collection: str, record_id: str, mutation: Mutation) -> None:
        key = (tenant_id, collection, record_id)
        with self._lock:
            record = mutation(deepcopy(self._records.get(key)))
            if record is None:
                self._records.pop(key, None)
            else:
                self._records[key] = deepcopy(record)
