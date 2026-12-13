from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Protocol
from uuid import uuid4

import httpx
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
)

from ..errors import ConflictError, NotFoundError, UnavailableError
from ..logging import CORRELATION_HEADER, request_correlation_id

INTERNAL_CALLER_HEADER = "X-Internal-Caller"
INTERNAL_CALLER_VALUE = "accord-api"


class WorkOrderDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    job_id: str
    agreement_id: str
    status: str
    asset_ids: list[str]
    scheduled_date: date | None = None
    assigned_user_id: str | None = None
    linked_change_id: str | None = None
    added_items: list[dict[str, JsonValue]] = Field(default_factory=list)
    notes: str | None = None
    completed_items: list[dict[str, JsonValue]] = Field(default_factory=list)
    completed_at: AwareDatetime | None = None
    version: PositiveInt = 1


class NewWorkOrder(BaseModel):
    """A job an organization books for one of its technicians."""

    job_id: str
    agreement_id: str
    asset_ids: list[str] = Field(default_factory=list)
    scheduled_date: date | None = None
    assigned_user_id: str | None = None
    notes: str | None = None


class StockLine(BaseModel):
    item_id: str
    available: NonNegativeInt
    unit: str


class InventoryItemDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    item_id: str
    available: NonNegativeInt
    unit: str
    version: PositiveInt = 1


class ScheduleSlotDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    slot_id: str
    starts_at: AwareDatetime
    capacity_minutes: NonNegativeInt
    assigned_user_id: str | None = None
    version: PositiveInt = 1


class BillingItemDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    billing_id: str
    job_id: str
    amount_minor: int
    currency: str
    status: str = "draft"
    change_id: str | None = None
    lines: list[dict[str, JsonValue]] = Field(default_factory=list)
    version: PositiveInt = 1


class InvoiceDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    invoice_id: str
    work_order_id: str
    billing_item_ids: list[str]
    amount_minor: int
    currency: str
    version: PositiveInt = 1


class PaymentDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tenant_id: str
    payment_id: str
    invoice_id: str
    amount_minor: int
    currency: str
    version: PositiveInt = 1


class MutationOutcome(BaseModel):
    ok: bool
    status_code: int
    external_id: str | None = None
    payload: dict[str, JsonValue] | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False
    unknown: bool = False
    replayed: bool = False
    latency_ms: int = 0


class _ActionLookupDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    response: dict[str, JsonValue]


class MockbizClientProtocol(Protocol):
    async def check_health(self) -> str: ...
    async def list_work_orders(self, tenant_id: str) -> list[WorkOrderDTO]: ...
    async def get_work_order(self, tenant_id: str, job_id: str) -> WorkOrderDTO: ...
    async def list_inventory(self, tenant_id: str) -> list[InventoryItemDTO]: ...
    async def list_schedule_slots(
        self, tenant_id: str, user_id: str | None = None
    ) -> list[ScheduleSlotDTO]: ...
    async def list_billing_items(
        self,
        tenant_id: str,
        *,
        work_order_id: str | None = None,
        change_id: str | None = None,
    ) -> list[BillingItemDTO]: ...
    async def list_invoices(
        self, tenant_id: str, *, work_order_id: str | None = None
    ) -> list[InvoiceDTO]: ...
    async def list_payments(
        self, tenant_id: str, *, invoice_id: str | None = None
    ) -> list[PaymentDTO]: ...
    async def reserve_inventory(
        self,
        tenant_id: str,
        *,
        sku: str,
        quantity: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def reserve_schedule(
        self,
        tenant_id: str,
        *,
        user_id: str,
        scheduled_date: str,
        minutes: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def patch_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        expected_version: int,
        changes: dict[str, JsonValue],
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def create_billing_item(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        lines: list[JsonValue],
        total: dict[str, JsonValue],
        change_id: str,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def complete_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        completed_items: list[dict[str, JsonValue]],
        completed_at: str | None,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def create_invoice(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        billing_item_ids: list[str],
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def create_payment(
        self,
        tenant_id: str,
        *,
        invoice_id: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome: ...
    async def get_action(
        self, tenant_id: str, idempotency_key: str
    ) -> dict[str, JsonValue] | None: ...
    async def reset_mockbiz(self) -> None: ...
    async def create_work_order(self, tenant_id: str, order: NewWorkOrder) -> WorkOrderDTO: ...
    async def ensure_schedule_slots(
        self, tenant_id: str, user_id: str, dates: list[date]
    ) -> None: ...
    async def ensure_inventory(self, tenant_id: str, items: list[StockLine]) -> None: ...


def _extract_external_id(payload: dict[str, JsonValue]) -> str | None:
    for field in ("reservation_id", "billing_id", "invoice_id", "payment_id", "job_id"):
        val = payload.get(field)
        if isinstance(val, str):
            return val
    return None


class MockbizClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 3.0,
        max_get_retries: int = 2,
        backoff_seconds: float = 0.05,
        transport: httpx.AsyncBaseTransport | None = None,
        auth: httpx.Auth | None = None,
    ) -> None:
        self.base_url = base_url
        self._timeout = timeout
        self._max_get_retries = max_get_retries
        self._backoff_seconds = backoff_seconds
        self._transport = transport
        self._auth = auth

    def _client(self, timeout: float | None = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self._timeout if timeout is None else timeout,
            transport=self._transport,
            auth=self._auth,
        )

    def _headers(self, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {INTERNAL_CALLER_HEADER: INTERNAL_CALLER_VALUE}
        cid = request_correlation_id.get()
        if cid:
            headers[CORRELATION_HEADER] = cid
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def _get(self, path: str, params: dict[str, str] | None = None) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self._max_get_retries + 1):
            try:
                async with self._client() as client:
                    response = await client.get(path, params=params, headers=self._headers())
                if response.status_code == 404:
                    raise NotFoundError(f"mockbiz resource not found: {path}")
                if response.status_code >= 500:
                    last_exc = UnavailableError(f"mockbiz returned {response.status_code}")
                    if attempt < self._max_get_retries:
                        await asyncio.sleep(self._backoff_seconds * (attempt + 1))
                        continue
                    raise last_exc
                if response.status_code >= 400:
                    raise UnavailableError(f"mockbiz rejected request: {response.status_code}")
                return response
            except NotFoundError:
                raise
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self._max_get_retries:
                    await asyncio.sleep(self._backoff_seconds * (attempt + 1))
                    continue
                raise UnavailableError("mockbiz unreachable") from exc
        raise UnavailableError("mockbiz unavailable") from last_exc

    async def _mutate(
        self,
        method: str,
        path: str,
        body: dict[str, JsonValue],
        idempotency_key: str,
    ) -> MutationOutcome:
        started = time.monotonic()
        try:
            async with self._client() as client:
                response = await client.request(
                    method,
                    path,
                    json=body,
                    headers=self._headers(idempotency_key=idempotency_key),
                )
        except httpx.TimeoutException as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            return MutationOutcome(
                ok=False,
                status_code=504,
                error_code="TIMEOUT",
                error_message=str(exc) or "Request timed out",
                retryable=True,
                unknown=True,
                latency_ms=elapsed,
            )
        except httpx.HTTPError as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            return MutationOutcome(
                ok=False,
                status_code=503,
                error_code="TRANSPORT_ERROR",
                error_message=str(exc),
                retryable=True,
                unknown=True,
                latency_ms=elapsed,
            )

        elapsed = int((time.monotonic() - started) * 1000)
        replayed = response.headers.get("Idempotent-Replay", "").lower() == "true"

        if 200 <= response.status_code < 300:
            payload = response.json()
            return MutationOutcome(
                ok=True,
                status_code=response.status_code,
                external_id=_extract_external_id(payload),
                payload=payload,
                replayed=replayed,
                latency_ms=elapsed,
            )

        err_code = f"HTTP_{response.status_code}"
        err_msg = response.text
        try:
            err_body = response.json()
            if isinstance(err_body, dict) and isinstance(err_body.get("error"), dict):
                err_code = str(err_body["error"].get("code", err_code))
                err_msg = str(err_body["error"].get("message", err_msg))
        except ValueError:
            pass

        is_timeout = response.status_code == 504
        is_5xx = response.status_code >= 500
        return MutationOutcome(
            ok=False,
            status_code=response.status_code,
            error_code=err_code,
            error_message=err_msg,
            retryable=is_5xx,
            unknown=is_timeout or is_5xx,
            latency_ms=elapsed,
        )

    async def check_health(self) -> str:
        try:
            async with self._client(timeout=2.0) as client:
                response = await client.get("/health")
                response.raise_for_status()
        except httpx.HTTPError:
            return "failed"
        return "ok"

    async def list_work_orders(self, tenant_id: str) -> list[WorkOrderDTO]:
        response = await self._get("/work-orders", params={"tenant_id": tenant_id})
        return [WorkOrderDTO.model_validate(item) for item in response.json()]

    async def get_work_order(self, tenant_id: str, job_id: str) -> WorkOrderDTO:
        response = await self._get(f"/work-orders/{job_id}", params={"tenant_id": tenant_id})
        return WorkOrderDTO.model_validate(response.json())

    async def list_inventory(self, tenant_id: str) -> list[InventoryItemDTO]:
        response = await self._get("/inventory", params={"tenant_id": tenant_id})
        return [InventoryItemDTO.model_validate(item) for item in response.json()]

    async def list_schedule_slots(
        self, tenant_id: str, user_id: str | None = None
    ) -> list[ScheduleSlotDTO]:
        params = {"tenant_id": tenant_id}
        if user_id is not None:
            params["user_id"] = user_id
        response = await self._get("/schedule/slots", params=params)
        return [ScheduleSlotDTO.model_validate(item) for item in response.json()]

    async def list_billing_items(
        self,
        tenant_id: str,
        *,
        work_order_id: str | None = None,
        change_id: str | None = None,
    ) -> list[BillingItemDTO]:
        params = {"tenant_id": tenant_id}
        if work_order_id is not None:
            params["work_order_id"] = work_order_id
        if change_id is not None:
            params["change_id"] = change_id
        response = await self._get("/billing/items", params=params)
        return [BillingItemDTO.model_validate(item) for item in response.json()]

    async def list_invoices(
        self, tenant_id: str, *, work_order_id: str | None = None
    ) -> list[InvoiceDTO]:
        params = {"tenant_id": tenant_id}
        if work_order_id is not None:
            params["work_order_id"] = work_order_id
        response = await self._get("/billing/invoices", params=params)
        return [InvoiceDTO.model_validate(item) for item in response.json()]

    async def list_payments(
        self, tenant_id: str, *, invoice_id: str | None = None
    ) -> list[PaymentDTO]:
        params = {"tenant_id": tenant_id}
        if invoice_id is not None:
            params["invoice_id"] = invoice_id
        response = await self._get("/billing/payments", params=params)
        return [PaymentDTO.model_validate(item) for item in response.json()]

    async def reserve_inventory(
        self,
        tenant_id: str,
        *,
        sku: str,
        quantity: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "POST",
            "/inventory/reservations",
            {
                "tenant_id": tenant_id,
                "sku": sku,
                "quantity": quantity,
                "work_order_id": work_order_id,
            },
            idempotency_key,
        )

    async def reserve_schedule(
        self,
        tenant_id: str,
        *,
        user_id: str,
        scheduled_date: str,
        minutes: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "POST",
            "/schedule/reservations",
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "date": scheduled_date,
                "minutes": minutes,
                "work_order_id": work_order_id,
            },
            idempotency_key,
        )

    async def patch_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        expected_version: int,
        changes: dict[str, JsonValue],
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "PATCH",
            f"/work-orders/{job_id}",
            {
                "tenant_id": tenant_id,
                "expected_version": expected_version,
                "changes": changes,
            },
            idempotency_key,
        )

    async def create_billing_item(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        lines: list[JsonValue],
        total: dict[str, JsonValue],
        change_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "POST",
            "/billing/items",
            {
                "tenant_id": tenant_id,
                "work_order_id": work_order_id,
                "lines": lines,
                "total": total,
                "change_id": change_id,
            },
            idempotency_key,
        )

    async def complete_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        completed_items: list[dict[str, JsonValue]],
        completed_at: str | None,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "tenant_id": tenant_id,
            "completed_items": list(completed_items),
        }
        if completed_at is not None:
            body["completed_at"] = completed_at
        return await self._mutate("POST", f"/work-orders/{job_id}/complete", body, idempotency_key)

    async def create_invoice(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        billing_item_ids: list[str],
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "POST",
            "/billing/invoices",
            {
                "tenant_id": tenant_id,
                "work_order_id": work_order_id,
                "billing_item_ids": list(billing_item_ids),
                "amount": {"amount_minor": amount_minor, "currency": currency},
            },
            idempotency_key,
        )

    async def create_payment(
        self,
        tenant_id: str,
        *,
        invoice_id: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        return await self._mutate(
            "POST",
            "/billing/payments",
            {
                "tenant_id": tenant_id,
                "invoice_id": invoice_id,
                "amount": {"amount_minor": amount_minor, "currency": currency},
            },
            idempotency_key,
        )

    async def get_action(self, tenant_id: str, idempotency_key: str) -> dict[str, JsonValue] | None:
        try:
            response = await self._get(
                f"/actions/{idempotency_key}", params={"tenant_id": tenant_id}
            )
            parsed = _ActionLookupDTO.model_validate(response.json())
            return parsed.response
        except NotFoundError:
            return None

    async def reset_mockbiz(self) -> None:
        async with self._client() as client:
            response = await client.post("/admin/reset", headers=self._headers())
            if response.status_code >= 400:
                raise UnavailableError(f"mockbiz reset failed: {response.status_code}")

    async def _setup_post(self, path: str, body: dict[str, JsonValue]) -> httpx.Response:
        try:
            async with self._client() as client:
                response = await client.post(path, json=body, headers=self._headers())
        except httpx.HTTPError as exc:
            raise UnavailableError("mockbiz unreachable") from exc
        if response.status_code == 409:
            raise ConflictError(f"mockbiz conflict on {path}", code="ALREADY_EXISTS")
        if response.status_code >= 400:
            raise UnavailableError(f"mockbiz rejected {path}: {response.status_code}")
        return response

    async def create_work_order(self, tenant_id: str, order: NewWorkOrder) -> WorkOrderDTO:
        body: dict[str, JsonValue] = {"tenant_id": tenant_id, **order.model_dump(mode="json")}
        response = await self._setup_post("/work-orders", body)
        return WorkOrderDTO.model_validate(response.json())

    async def ensure_schedule_slots(self, tenant_id: str, user_id: str, dates: list[date]) -> None:
        await self._setup_post(
            "/schedule/slots",
            {"tenant_id": tenant_id, "user_id": user_id, "dates": [d.isoformat() for d in dates]},
        )

    async def ensure_inventory(self, tenant_id: str, items: list[StockLine]) -> None:
        await self._setup_post(
            "/inventory/items",
            {"tenant_id": tenant_id, "items": [i.model_dump(mode="json") for i in items]},
        )


def _default_work_orders() -> list[WorkOrderDTO]:
    return [
        WorkOrderDTO(
            tenant_id="t_acme",
            job_id="WO-1001",
            agreement_id="AGR-001",
            status="scheduled",
            asset_ids=[f"AC-{number:02}" for number in range(1, 11)],
            scheduled_date=date(2026, 12, 15),
            assigned_user_id="u_worker_ravi",
            version=1,
        ),
        WorkOrderDTO(
            tenant_id="t_acme",
            job_id="WO-2001",
            agreement_id="AGR-002",
            status="scheduled",
            asset_ids=[],
            scheduled_date=date(2026, 12, 12),
            assigned_user_id="u_worker_lakshmi",
            version=1,
        ),
        WorkOrderDTO(
            tenant_id="t_globex",
            job_id="WO-GLX-1",
            agreement_id="AGR-GLX-001",
            status="pending",
            asset_ids=[],
            scheduled_date=None,
            assigned_user_id=None,
            version=1,
        ),
    ]


def _default_inventory() -> list[InventoryItemDTO]:
    return [
        InventoryItemDTO(tenant_id="t_acme", item_id="filter-std", available=40, unit="piece"),
        InventoryItemDTO(tenant_id="t_acme", item_id="ref-r410a", available=12_000, unit="g"),
        InventoryItemDTO(tenant_id="t_acme", item_id="ref-r32", available=0, unit="g"),
        InventoryItemDTO(tenant_id="t_acme", item_id="socket-6a", available=25, unit="piece"),
    ]


def _default_schedule_slots() -> list[ScheduleSlotDTO]:
    return [
        ScheduleSlotDTO(
            tenant_id="t_acme",
            slot_id=f"{user_id}:2026-12-{day:02}",
            assigned_user_id=user_id,
            starts_at=datetime(2026, 12, day, 4, 30, tzinfo=UTC),
            capacity_minutes=240,
        )
        for user_id, days in (
            ("u_worker_ravi", (9, 10, 15, 16)),
            ("u_worker_lakshmi", (12, 13, 14, 15)),
        )
        for day in days
    ]


class FakeMockbizClient:
    """In-memory mockbiz client with idempotency, fault injection, and spy call counters."""

    def __init__(self, work_orders: list[WorkOrderDTO] | None = None) -> None:
        self._work_orders: dict[tuple[str, str], WorkOrderDTO] = {}
        self._inventory: dict[tuple[str, str], InventoryItemDTO] = {}
        self._slots: dict[tuple[str, str], ScheduleSlotDTO] = {}
        self._billing: dict[tuple[str, str], BillingItemDTO] = {}
        self._invoices: dict[tuple[str, str], InvoiceDTO] = {}
        self._payments: dict[tuple[str, str], PaymentDTO] = {}
        self._idempotency: dict[tuple[str, str], tuple[str, dict[str, JsonValue]]] = {}
        self._faults: list[dict[str, object]] = []
        self.mutation_calls: list[tuple[str, str]] = []
        self.unavailable = False
        self.reset(work_orders)

    def reset(self, work_orders: list[WorkOrderDTO] | None = None) -> None:
        self._work_orders.clear()
        self._inventory.clear()
        self._slots.clear()
        self._billing.clear()
        self._invoices.clear()
        self._payments.clear()
        self._idempotency.clear()
        self._faults.clear()
        self.mutation_calls.clear()
        for wo in _default_work_orders() if work_orders is None else work_orders:
            self._work_orders[(wo.tenant_id, wo.job_id)] = wo.model_copy(deep=True)
        for item in _default_inventory():
            self._inventory[(item.tenant_id, item.item_id)] = item.model_copy(deep=True)
        for slot in _default_schedule_slots():
            self._slots[(slot.tenant_id, slot.slot_id)] = slot.model_copy(deep=True)

    def inject_fault(
        self,
        endpoint: str,
        *,
        mode: str = "timeout",
        count: int = 1,
        commit_before_fault: bool = False,
    ) -> None:
        self._faults.append(
            {
                "endpoint": endpoint,
                "mode": mode,
                "remaining": count,
                "commit_before_fault": commit_before_fault,
            }
        )

    def set_inventory(self, tenant_id: str, item_id: str, available: int) -> None:
        item = self._inventory[(tenant_id, item_id)]
        self._inventory[(tenant_id, item_id)] = item.model_copy(
            update={"available": available, "version": item.version + 1}
        )

    def _consume_fault(self, endpoint: str) -> tuple[str, bool] | None:
        for rule in self._faults:
            remaining = int(str(rule["remaining"]))
            if remaining > 0 and rule["endpoint"] in {endpoint, "*"}:
                rule["remaining"] = remaining - 1
                return str(rule["mode"]), bool(rule["commit_before_fault"])
        return None

    def _fault_outcome(self, mode: str) -> MutationOutcome:
        if mode == "timeout":
            return MutationOutcome(
                ok=False,
                status_code=504,
                error_code="INJECTED_TIMEOUT",
                error_message="Injected timeout",
                retryable=True,
                unknown=True,
            )
        if mode == "conflict":
            return MutationOutcome(
                ok=False,
                status_code=409,
                error_code="INJECTED_CONFLICT",
                error_message="Injected conflict",
                retryable=False,
                unknown=False,
            )
        return MutationOutcome(
            ok=False,
            status_code=500,
            error_code="INJECTED_ERROR",
            error_message="Injected error",
            retryable=True,
            unknown=True,
        )

    def _hash_req(self, endpoint: str, tenant_id: str, body: dict[str, JsonValue]) -> str:
        raw = json.dumps(
            {"endpoint": endpoint, "tenant_id": tenant_id, "body": body},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    async def check_health(self) -> str:
        return "failed" if self.unavailable else "ok"

    async def list_work_orders(self, tenant_id: str) -> list[WorkOrderDTO]:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        items = [
            wo.model_copy(deep=True)
            for (t_id, _), wo in self._work_orders.items()
            if t_id == tenant_id
        ]
        return sorted(items, key=lambda wo: wo.job_id)

    async def get_work_order(self, tenant_id: str, job_id: str) -> WorkOrderDTO:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        order = self._work_orders.get((tenant_id, job_id))
        if order is None:
            raise NotFoundError(f"Work order {job_id} not found")
        return order.model_copy(deep=True)

    async def list_inventory(self, tenant_id: str) -> list[InventoryItemDTO]:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        items = [
            item.model_copy(deep=True)
            for (t_id, _), item in self._inventory.items()
            if t_id == tenant_id
        ]
        return sorted(items, key=lambda item: item.item_id)

    async def list_schedule_slots(
        self, tenant_id: str, user_id: str | None = None
    ) -> list[ScheduleSlotDTO]:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        items = [
            slot.model_copy(deep=True)
            for (t_id, _), slot in self._slots.items()
            if t_id == tenant_id and (user_id is None or slot.assigned_user_id == user_id)
        ]
        return sorted(items, key=lambda slot: (slot.starts_at, slot.slot_id))

    async def list_billing_items(
        self,
        tenant_id: str,
        *,
        work_order_id: str | None = None,
        change_id: str | None = None,
    ) -> list[BillingItemDTO]:
        items = [
            item.model_copy(deep=True)
            for (t_id, _), item in self._billing.items()
            if t_id == tenant_id
            and (work_order_id is None or item.job_id == work_order_id)
            and (change_id is None or item.change_id == change_id)
        ]
        return sorted(items, key=lambda i: i.billing_id)

    async def list_invoices(
        self, tenant_id: str, *, work_order_id: str | None = None
    ) -> list[InvoiceDTO]:
        items = [
            inv.model_copy(deep=True)
            for (t_id, _), inv in self._invoices.items()
            if t_id == tenant_id and (work_order_id is None or inv.work_order_id == work_order_id)
        ]
        return sorted(items, key=lambda i: i.invoice_id)

    async def list_payments(
        self, tenant_id: str, *, invoice_id: str | None = None
    ) -> list[PaymentDTO]:
        items = [
            pay.model_copy(deep=True)
            for (t_id, _), pay in self._payments.items()
            if t_id == tenant_id and (invoice_id is None or pay.invoice_id == invoice_id)
        ]
        return sorted(items, key=lambda p: p.payment_id)

    def _run_fake_mutation(
        self,
        endpoint: str,
        tenant_id: str,
        idempotency_key: str,
        body: dict[str, JsonValue],
        apply_fn: Callable[[], MutationOutcome],
    ) -> MutationOutcome:
        self.mutation_calls.append((endpoint, idempotency_key))
        digest = self._hash_req(endpoint, tenant_id, body)
        existing = self._idempotency.get((tenant_id, idempotency_key))
        if existing is not None:
            if existing[0] != digest:
                return MutationOutcome(
                    ok=False,
                    status_code=422,
                    error_code="IDEMPOTENCY_MISMATCH",
                    error_message="Payload mismatch for idempotency key",
                )
            return MutationOutcome(
                ok=True,
                status_code=200,
                external_id=_extract_external_id(existing[1]),
                payload=existing[1],
                replayed=True,
            )

        fault = self._consume_fault(endpoint)
        if fault is not None and not fault[1]:
            return self._fault_outcome(fault[0])

        outcome = apply_fn()
        if outcome.ok and outcome.payload is not None:
            self._idempotency[(tenant_id, idempotency_key)] = (digest, outcome.payload)
        if fault is not None and fault[1]:
            return self._fault_outcome(fault[0])
        return outcome

    async def reserve_inventory(
        self,
        tenant_id: str,
        *,
        sku: str,
        quantity: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "sku": sku,
            "quantity": quantity,
            "work_order_id": work_order_id,
        }

        def apply() -> MutationOutcome:
            item = self._inventory.get((tenant_id, sku))
            if item is None:
                return MutationOutcome(ok=False, status_code=404, error_code="NOT_FOUND")
            if item.available < quantity:
                return MutationOutcome(ok=False, status_code=409, error_code="INSUFFICIENT_STOCK")
            self._inventory[(tenant_id, sku)] = item.model_copy(
                update={"available": item.available - quantity, "version": item.version + 1}
            )
            res_id = f"invres_{uuid4().hex[:12]}"
            payload: dict[str, JsonValue] = {
                "tenant_id": tenant_id,
                "reservation_id": res_id,
                "sku": sku,
                "quantity": quantity,
                "work_order_id": work_order_id,
                "version": 1,
            }
            return MutationOutcome(ok=True, status_code=201, external_id=res_id, payload=payload)

        return self._run_fake_mutation(
            "POST /inventory/reservations", tenant_id, idempotency_key, body, apply
        )

    async def reserve_schedule(
        self,
        tenant_id: str,
        *,
        user_id: str,
        scheduled_date: str,
        minutes: int,
        work_order_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "user_id": user_id,
            "date": scheduled_date,
            "minutes": minutes,
            "work_order_id": work_order_id,
        }

        def apply() -> MutationOutcome:
            slot_id = f"{user_id}:{scheduled_date}"
            slot = self._slots.get((tenant_id, slot_id))
            if slot is None or slot.capacity_minutes < minutes:
                return MutationOutcome(ok=False, status_code=409, error_code="SLOT_UNAVAILABLE")
            self._slots[(tenant_id, slot_id)] = slot.model_copy(
                update={
                    "capacity_minutes": slot.capacity_minutes - minutes,
                    "version": slot.version + 1,
                }
            )
            res_id = f"schres_{uuid4().hex[:12]}"
            payload: dict[str, JsonValue] = {
                "tenant_id": tenant_id,
                "reservation_id": res_id,
                "slot_id": slot_id,
                "user_id": user_id,
                "scheduled_date": scheduled_date,
                "minutes": minutes,
                "work_order_id": work_order_id,
                "version": 1,
            }
            return MutationOutcome(ok=True, status_code=201, external_id=res_id, payload=payload)

        return self._run_fake_mutation(
            "POST /schedule/reservations", tenant_id, idempotency_key, body, apply
        )

    async def patch_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        expected_version: int,
        changes: dict[str, JsonValue],
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "job_id": job_id,
            "expected_version": expected_version,
            "changes": changes,
        }

        def apply() -> MutationOutcome:
            order = self._work_orders.get((tenant_id, job_id))
            if order is None:
                return MutationOutcome(ok=False, status_code=404, error_code="NOT_FOUND")
            if order.version != expected_version:
                return MutationOutcome(ok=False, status_code=409, error_code="VERSION_CONFLICT")
            updates: dict[str, object] = {"version": order.version + 1}
            if "added_items" in changes and isinstance(changes["added_items"], list):
                updates["added_items"] = [*order.added_items, *changes["added_items"]]
            if "scheduled_date" in changes and isinstance(changes["scheduled_date"], str):
                updates["scheduled_date"] = date.fromisoformat(changes["scheduled_date"])
            if "notes" in changes and isinstance(changes["notes"], str):
                updates["notes"] = changes["notes"]
            if "linked_change_id" in changes and isinstance(changes["linked_change_id"], str):
                updates["linked_change_id"] = changes["linked_change_id"]
            saved = order.model_copy(update=updates)
            self._work_orders[(tenant_id, job_id)] = saved
            payload = saved.model_dump(mode="json")
            return MutationOutcome(ok=True, status_code=200, external_id=job_id, payload=payload)

        return self._run_fake_mutation(
            "PATCH /work-orders/{id}", tenant_id, idempotency_key, body, apply
        )

    async def create_billing_item(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        lines: list[JsonValue],
        total: dict[str, JsonValue],
        change_id: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "work_order_id": work_order_id,
            "lines": lines,
            "total": total,
            "change_id": change_id,
        }

        def apply() -> MutationOutcome:
            billing_id = f"bill_{uuid4().hex[:12]}"
            amount_minor = int(str(total["amount_minor"]))
            currency = str(total["currency"])
            item = BillingItemDTO(
                tenant_id=tenant_id,
                billing_id=billing_id,
                job_id=work_order_id,
                amount_minor=amount_minor,
                currency=currency,
                status="draft",
                change_id=change_id,
                lines=[line for line in lines if isinstance(line, dict)],
                version=1,
            )
            self._billing[(tenant_id, billing_id)] = item
            payload = item.model_dump(mode="json")
            return MutationOutcome(
                ok=True, status_code=201, external_id=billing_id, payload=payload
            )

        return self._run_fake_mutation(
            "POST /billing/items", tenant_id, idempotency_key, body, apply
        )

    async def complete_work_order(
        self,
        tenant_id: str,
        *,
        job_id: str,
        completed_items: list[dict[str, JsonValue]],
        completed_at: str | None,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "job_id": job_id,
            "completed_items": list(completed_items),
            "completed_at": completed_at,
        }

        def apply() -> MutationOutcome:
            order = self._work_orders.get((tenant_id, job_id))
            if order is None:
                return MutationOutcome(ok=False, status_code=404, error_code="NOT_FOUND")
            ts = (
                datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
                if completed_at
                else datetime.now(UTC)
            )
            saved = order.model_copy(
                update={
                    "status": "completed",
                    "completed_items": list(completed_items),
                    "completed_at": ts,
                    "version": order.version + 1,
                }
            )
            self._work_orders[(tenant_id, job_id)] = saved
            return MutationOutcome(
                ok=True, status_code=200, external_id=job_id, payload=saved.model_dump(mode="json")
            )

        return self._run_fake_mutation(
            "POST /work-orders/{id}/complete", tenant_id, idempotency_key, body, apply
        )

    async def create_invoice(
        self,
        tenant_id: str,
        *,
        work_order_id: str,
        billing_item_ids: list[str],
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "work_order_id": work_order_id,
            "billing_item_ids": list(billing_item_ids),
            "amount_minor": amount_minor,
            "currency": currency,
        }

        def apply() -> MutationOutcome:
            inv_id = f"inv_{uuid4().hex[:12]}"
            inv = InvoiceDTO(
                tenant_id=tenant_id,
                invoice_id=inv_id,
                work_order_id=work_order_id,
                billing_item_ids=list(billing_item_ids),
                amount_minor=amount_minor,
                currency=currency,
                version=1,
            )
            self._invoices[(tenant_id, inv_id)] = inv
            return MutationOutcome(
                ok=True, status_code=201, external_id=inv_id, payload=inv.model_dump(mode="json")
            )

        return self._run_fake_mutation(
            "POST /billing/invoices", tenant_id, idempotency_key, body, apply
        )

    async def create_payment(
        self,
        tenant_id: str,
        *,
        invoice_id: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> MutationOutcome:
        body: dict[str, JsonValue] = {
            "invoice_id": invoice_id,
            "amount_minor": amount_minor,
            "currency": currency,
        }

        def apply() -> MutationOutcome:
            if (tenant_id, invoice_id) not in self._invoices:
                return MutationOutcome(ok=False, status_code=404, error_code="NOT_FOUND")
            pay_id = f"pay_{uuid4().hex[:12]}"
            pay = PaymentDTO(
                tenant_id=tenant_id,
                payment_id=pay_id,
                invoice_id=invoice_id,
                amount_minor=amount_minor,
                currency=currency,
                version=1,
            )
            self._payments[(tenant_id, pay_id)] = pay
            return MutationOutcome(
                ok=True, status_code=201, external_id=pay_id, payload=pay.model_dump(mode="json")
            )

        return self._run_fake_mutation(
            "POST /billing/payments", tenant_id, idempotency_key, body, apply
        )

    async def get_action(self, tenant_id: str, idempotency_key: str) -> dict[str, JsonValue] | None:
        entry = self._idempotency.get((tenant_id, idempotency_key))
        return dict(entry[1]) if entry is not None else None

    async def reset_mockbiz(self) -> None:
        self.reset()

    async def create_work_order(self, tenant_id: str, order: NewWorkOrder) -> WorkOrderDTO:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        key = (tenant_id, order.job_id)
        if key in self._work_orders:
            raise ConflictError(f"Work order {order.job_id} exists", code="ALREADY_EXISTS")
        created = WorkOrderDTO(
            tenant_id=tenant_id,
            status="scheduled" if order.scheduled_date is not None else "pending",
            **order.model_dump(),
        )
        self._work_orders[key] = created
        return created.model_copy(deep=True)

    async def ensure_schedule_slots(self, tenant_id: str, user_id: str, dates: list[date]) -> None:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        for day in dates:
            slot_id = f"{user_id}:{day.isoformat()}"
            self._slots.setdefault(
                (tenant_id, slot_id),
                ScheduleSlotDTO(
                    tenant_id=tenant_id,
                    slot_id=slot_id,
                    assigned_user_id=user_id,
                    starts_at=datetime(day.year, day.month, day.day, 4, 30, tzinfo=UTC),
                    capacity_minutes=240,
                ),
            )

    async def ensure_inventory(self, tenant_id: str, items: list[StockLine]) -> None:
        if self.unavailable:
            raise UnavailableError("mockbiz unavailable")
        for line in items:
            self._inventory.setdefault(
                (tenant_id, line.item_id),
                InventoryItemDTO(tenant_id=tenant_id, **line.model_dump()),
            )
