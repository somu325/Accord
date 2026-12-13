import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, JsonValue


class StaleVersionError(ValueError):
    """The record is missing or its persisted version changed."""


class RecordExistsError(ValueError):
    """A record with this ID already exists in this tenant."""


@dataclass(frozen=True)
class StoredRecord:
    data: dict[str, JsonValue]
    version: int


type Mutation = Callable[[StoredRecord | None], StoredRecord | None]


class Storage(Protocol):
    def delete_tenant(self, tenant_id: str) -> None: ...
    def get(self, tenant_id: str, collection: str, record_id: str) -> StoredRecord | None: ...
    def list(self, tenant_id: str, collection: str) -> list[StoredRecord]: ...
    def mutate(
        self, tenant_id: str, collection: str, record_id: str, mutation: Mutation
    ) -> None: ...


class AppendRepository[T](Protocol):
    def get(self, tenant_id: str, record_id: str) -> T | None: ...
    def list(
        self, tenant_id: str, *, filters: Mapping[str, JsonValue] | None = None
    ) -> list[T]: ...
    def put(self, tenant_id: str, entity: T) -> T: ...


class Repository[T](AppendRepository[T], Protocol):
    def version(self, tenant_id: str, record_id: str) -> int | None: ...
    def update(self, tenant_id: str, entity: T, expected_version: int) -> T: ...
    def delete(self, tenant_id: str, record_id: str, expected_version: int) -> None: ...


def _segment(value: str) -> str:
    if not value or "/" in value or value in {".", ".."}:
        raise ValueError("A repository key must be a single nonempty path segment")
    return value


class Collection[T: BaseModel]:
    _stamp_version = False

    def __init__(
        self, storage: Storage, name: str, model: type[T], identify: Callable[[T], str]
    ) -> None:
        self._storage = storage
        self._name = name
        self._model = model
        self._identify = identify

    def _encode(self, tenant_id: str, entity: T, version: int) -> StoredRecord:
        data = entity.model_dump(mode="json")
        if "tenant_id" in data and data["tenant_id"] != tenant_id:
            raise ValueError("Record tenant does not match repository tenant")
        if self._stamp_version and "version" in data:
            data["version"] = version
        return StoredRecord(data, version)

    def _decode(self, record: StoredRecord) -> T:
        return self._model.model_validate_json(json.dumps(record.data))

    def get(self, tenant_id: str, record_id: str) -> T | None:
        record = self._storage.get(_segment(tenant_id), self._name, _segment(record_id))
        return self._decode(record) if record else None

    def list(self, tenant_id: str, *, filters: Mapping[str, JsonValue] | None = None) -> list[T]:
        records = self._storage.list(_segment(tenant_id), self._name)
        return [
            self._decode(record)
            for record in records
            if not filters
            or all(
                key in record.data and record.data[key] == value for key, value in filters.items()
            )
        ]

    def put(self, tenant_id: str, entity: T) -> T:
        record_id = _segment(self._identify(entity))
        record = self._encode(_segment(tenant_id), entity, 1)

        def create(existing: StoredRecord | None) -> StoredRecord:
            if existing is not None:
                raise RecordExistsError(record_id)
            return record

        self._storage.mutate(tenant_id, self._name, record_id, create)
        return self._decode(record)


class MutableCollection[T: BaseModel](Collection[T]):
    _stamp_version = True

    def version(self, tenant_id: str, record_id: str) -> int | None:
        record = self._storage.get(_segment(tenant_id), self._name, _segment(record_id))
        return record.version if record else None

    def update(self, tenant_id: str, entity: T, expected_version: int) -> T:
        record_id = _segment(self._identify(entity))
        record = self._encode(_segment(tenant_id), entity, expected_version + 1)

        def replace(existing: StoredRecord | None) -> StoredRecord:
            _require_version(record_id, existing, expected_version)
            return record

        self._storage.mutate(tenant_id, self._name, record_id, replace)
        return self._decode(record)

    def delete(self, tenant_id: str, record_id: str, expected_version: int) -> None:
        def remove(existing: StoredRecord | None) -> None:
            _require_version(record_id, existing, expected_version)

        self._storage.mutate(_segment(tenant_id), self._name, _segment(record_id), remove)


def _require_version(record_id: str, existing: StoredRecord | None, expected: int) -> None:
    if existing is None or type(expected) is not int or existing.version != expected:
        actual = existing.version if existing is not None else None
        raise StaleVersionError(f"{record_id}: expected version {expected}, found {actual}")
