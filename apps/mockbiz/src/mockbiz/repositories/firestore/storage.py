from typing import cast

from google.cloud.firestore import Client, Transaction, transactional
from google.cloud.firestore_v1 import CollectionReference, DocumentReference, DocumentSnapshot
from pydantic import JsonValue

from ..base import Mutation, StoredRecord, _segment


def _read(snapshot: DocumentSnapshot[DocumentReference]) -> StoredRecord | None:
    fields = snapshot.to_dict()
    if fields is None:
        return None
    return StoredRecord(cast(dict[str, JsonValue], fields["data"]), cast(int, fields["version"]))


class FirestoreStorage:
    def __init__(self, client: Client) -> None:
        self._client = client

    def delete_tenant(self, tenant_id: str) -> None:
        tenant = self._client.collection("tenants").document(_segment(tenant_id))
        self._client.recursive_delete(tenant)
        if tenant.get().exists or next(tenant.collections(), None) is not None:
            raise RuntimeError(f"Could not clear demo tenant {tenant_id}")

    def _collection(self, tenant_id: str, name: str) -> CollectionReference:
        return self._client.collection("tenants", tenant_id, name)

    def get(self, tenant_id: str, collection: str, record_id: str) -> StoredRecord | None:
        return _read(self._collection(tenant_id, collection).document(record_id).get())

    def list(self, tenant_id: str, collection: str) -> list[StoredRecord]:
        return [
            record
            for snapshot in self._collection(tenant_id, collection).stream()
            if (record := _read(snapshot)) is not None
        ]

    def mutate(self, tenant_id: str, collection: str, record_id: str, mutation: Mutation) -> None:
        ref = self._collection(tenant_id, collection).document(record_id)

        @transactional
        def apply(transaction: Transaction) -> None:
            record = mutation(_read(ref.get(transaction=transaction)))
            if record is None:
                transaction.delete(ref)
            else:
                transaction.set(ref, {"data": record.data, "version": record.version})

        apply(self._client.transaction())
