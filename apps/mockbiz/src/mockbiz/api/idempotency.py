from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock
from typing import Literal

from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, JsonValue, PositiveInt

from ..container import Container
from ..repositories.models import IdempotencyRecord
from .deps import MockbizHttpError

FaultMode = Literal["timeout", "error_500", "conflict"]


class FaultRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str
    mode: FaultMode
    count: PositiveInt = 1
    commit_before_fault: bool = False


@dataclass
class _ActiveFault:
    endpoint: str
    mode: FaultMode
    remaining: int
    commit_before_fault: bool


class FaultController:
    def __init__(self) -> None:
        self._lock = RLock()
        self._rules: list[_ActiveFault] = []

    def add(self, rule: FaultRule) -> None:
        with self._lock:
            self._rules.append(
                _ActiveFault(
                    endpoint=rule.endpoint,
                    mode=rule.mode,
                    remaining=rule.count,
                    commit_before_fault=rule.commit_before_fault,
                )
            )

    def clear(self) -> None:
        with self._lock:
            self._rules.clear()

    def list_rules(self) -> list[dict[str, JsonValue]]:
        with self._lock:
            return [
                {
                    "endpoint": r.endpoint,
                    "mode": r.mode,
                    "remaining": r.remaining,
                    "commit_before_fault": r.commit_before_fault,
                }
                for r in self._rules
                if r.remaining > 0
            ]

    def consume(self, endpoint: str) -> tuple[FaultMode, bool] | None:
        with self._lock:
            for rule in self._rules:
                if rule.remaining > 0 and (rule.endpoint == endpoint or rule.endpoint == "*"):
                    rule.remaining -= 1
                    return rule.mode, rule.commit_before_fault
            return None


def _raise_fault(mode: FaultMode) -> None:
    if mode == "timeout":
        raise MockbizHttpError(504, "INJECTED_TIMEOUT", "Injected gateway timeout.")
    if mode == "conflict":
        raise MockbizHttpError(409, "INJECTED_CONFLICT", "Injected conflict.")
    raise MockbizHttpError(500, "INJECTED_ERROR", "Injected internal error.")


def request_hash(endpoint: str, tenant_id: str, payload: dict[str, JsonValue]) -> str:
    canonical = json.dumps(
        {"endpoint": endpoint, "tenant_id": tenant_id, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def run_idempotent(
    *,
    container: Container,
    faults: FaultController,
    faults_enabled: bool,
    endpoint: str,
    tenant_id: str,
    idempotency_key: str | None,
    payload: dict[str, JsonValue],
    execute: Callable[[], dict[str, JsonValue]],
    created_status: int = 200,
) -> JSONResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise MockbizHttpError(
            422, "MISSING_IDEMPOTENCY_KEY", "Idempotency-Key header is required."
        )
    key = idempotency_key.strip()
    digest = request_hash(endpoint, tenant_id, payload)

    existing = container.idempotency.get(tenant_id, key)
    if existing is not None:
        if existing.request_hash != digest:
            raise MockbizHttpError(
                422,
                "IDEMPOTENCY_MISMATCH",
                "Idempotency-Key was already used with a different request payload.",
            )
        return JSONResponse(
            status_code=200,
            content=existing.response,
            headers={"Idempotent-Replay": "true"},
        )

    fault = faults.consume(endpoint) if faults_enabled else None
    if fault is not None and not fault[1]:
        _raise_fault(fault[0])

    result = execute()
    container.idempotency.put(
        tenant_id,
        IdempotencyRecord(
            tenant_id=tenant_id,
            key=key,
            request_hash=digest,
            response=result,
        ),
    )

    if fault is not None and fault[1]:
        _raise_fault(fault[0])

    return JSONResponse(status_code=created_status, content=result)
