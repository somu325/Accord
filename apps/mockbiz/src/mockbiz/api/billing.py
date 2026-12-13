from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictInt

from ..repositories.models import BillingItem, InvoiceRecord, PaymentRecord
from .deps import MockbizHttpError, require_internal_caller
from .idempotency import run_idempotent

router = APIRouter(
    prefix="/billing",
    tags=["billing"],
    dependencies=[Depends(require_internal_caller)],
)


class MoneyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: StrictInt
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class CreateBillingItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    work_order_id: str
    lines: list[dict[str, JsonValue]]
    total: MoneyInput
    change_id: str


class CreateInvoiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    work_order_id: str
    billing_item_ids: list[str] = Field(default_factory=list)
    amount: MoneyInput


class CreatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    invoice_id: str
    amount: MoneyInput


@router.get("/items", operation_id="list_billing_items", response_model=list[BillingItem])
async def list_billing_items(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
    work_order_id: Annotated[str | None, Query()] = None,
    change_id: Annotated[str | None, Query()] = None,
) -> list[BillingItem]:
    container = request.app.state.container
    items: list[BillingItem] = container.billing.list(tenant_id)
    if work_order_id is not None:
        items = [i for i in items if i.job_id == work_order_id]
    if change_id is not None:
        items = [i for i in items if i.change_id == change_id]
    return sorted(items, key=lambda i: i.billing_id)


@router.post("/items", operation_id="create_billing_item", response_model=BillingItem)
async def create_billing_item(
    payload: CreateBillingItemRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        item = BillingItem(
            tenant_id=payload.tenant_id,
            billing_id=f"bill_{uuid4().hex[:12]}",
            job_id=payload.work_order_id,
            amount_minor=payload.total.amount_minor,
            currency=payload.total.currency,
            status="draft",
            change_id=payload.change_id,
            lines=list(payload.lines),
            version=1,
        )
        saved: BillingItem = container.billing.put(payload.tenant_id, item)
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /billing/items",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=201,
    )


@router.get("/invoices", operation_id="list_invoices", response_model=list[InvoiceRecord])
async def list_invoices(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
    work_order_id: Annotated[str | None, Query()] = None,
) -> list[InvoiceRecord]:
    container = request.app.state.container
    filters = {"work_order_id": work_order_id} if work_order_id is not None else None
    items: list[InvoiceRecord] = container.invoices.list(tenant_id, filters=filters)
    return sorted(items, key=lambda i: i.invoice_id)


@router.post("/invoices", operation_id="create_invoice", response_model=InvoiceRecord)
async def create_invoice(
    payload: CreateInvoiceRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        inv = InvoiceRecord(
            tenant_id=payload.tenant_id,
            invoice_id=f"inv_{uuid4().hex[:12]}",
            work_order_id=payload.work_order_id,
            billing_item_ids=list(payload.billing_item_ids),
            amount_minor=payload.amount.amount_minor,
            currency=payload.amount.currency,
            version=1,
        )
        saved: InvoiceRecord = container.invoices.put(payload.tenant_id, inv)
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /billing/invoices",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=201,
    )


@router.get("/payments", operation_id="list_payments", response_model=list[PaymentRecord])
async def list_payments(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
    invoice_id: Annotated[str | None, Query()] = None,
) -> list[PaymentRecord]:
    container = request.app.state.container
    filters = {"invoice_id": invoice_id} if invoice_id is not None else None
    items: list[PaymentRecord] = container.payments.list(tenant_id, filters=filters)
    return sorted(items, key=lambda p: p.payment_id)


@router.post("/payments", operation_id="create_payment", response_model=PaymentRecord)
async def create_payment(
    payload: CreatePaymentRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        invoice = container.invoices.get(payload.tenant_id, payload.invoice_id)
        if invoice is None:
            raise MockbizHttpError(404, "NOT_FOUND", f"Invoice {payload.invoice_id} not found.")
        payment = PaymentRecord(
            tenant_id=payload.tenant_id,
            payment_id=f"pay_{uuid4().hex[:12]}",
            invoice_id=payload.invoice_id,
            amount_minor=payload.amount.amount_minor,
            currency=payload.amount.currency,
            version=1,
        )
        saved: PaymentRecord = container.payments.put(payload.tenant_id, payment)
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /billing/payments",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=201,
    )
