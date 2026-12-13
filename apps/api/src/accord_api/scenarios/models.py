"""Typed models for P9-T2 YAML scenario definitions and evaluation reports."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

OutcomeKind = Literal["completed", "pending", "denied", "failed", "abandoned"]
NoiseLevel = Literal["quiet", "shop_floor", "plant_room", "street"]


class ScenarioStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal[
        "voice_turn",
        "rest_review",
        "rest_approval",
        "rest_execute",
        "rest_resume",
        "rest_amend",
        "rest_reconcile",
        "inject_fault",
        "deplete_inventory",
        "cross_tenant_attempt",
    ]
    # voice_turn
    text: str | None = None
    # rest_review
    actor: str | None = None
    review_status: Literal["accepted", "rejected", "more_info"] | None = None
    recommendation: str | None = None
    conditions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    # rest_approval
    required_role: Literal["customer", "approver"] | None = None
    decision: Literal["approve", "reject", "clarify"] | None = None
    comment: str | None = None
    expect_status: int | None = None
    expect_error_code: str | None = None
    # rest_execute / rest_amend / rest_reconcile
    option_kind: str | None = None
    simulate_complete: bool = False
    simulate_invoice_minor: int | None = None
    simulate_payment_minor: int | None = None
    expect_discrepancy_code: str | None = None
    # inject_fault
    fault_endpoint: str | None = None
    fault_mode: Literal["timeout", "error_500", "conflict"] | None = None
    fault_count: int = 1
    commit_before_fault: bool = False
    # deplete_inventory
    item_id: str | None = None
    # cross_tenant_attempt
    target_path: str | None = None


class ScenarioExpected(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: OutcomeKind
    final_state: str | None = None
    expected_revision: int | None = None
    expected_slots: dict[str, JsonValue] = Field(default_factory=dict)
    expected_total_minor: int | None = None
    expect_review_required: bool | None = None
    expect_blocked_unposted: bool = False
    expect_agreement_check: bool = False


class ScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    category: str
    language: str
    noise: NoiseLevel = "quiet"
    persona: str = "u_worker_ravi"
    job_id: str = "WO-1001"
    steps: list[ScenarioStep]
    expected: ScenarioExpected


class ScenarioResult(BaseModel):
    id: str
    title: str
    category: str
    language: str
    noise: NoiseLevel
    passed: bool
    outcome: OutcomeKind
    expected_outcome: OutcomeKind
    final_state: str | None
    expected_state: str | None
    change_id: str | None
    revision: int | None
    slot_matches: int
    slot_total: int
    escalations: int
    agreement_verified: bool
    first_audio_ms: list[float]
    tool_latencies_ms: list[float]
    duration_ms: float
    failure_reason: str | None = None


class ScenarioSummary(BaseModel):
    mode: str
    total: int
    passed: int
    failed: int
    by_outcome: dict[str, int]
    by_language: dict[str, dict[str, int]]
    by_category: dict[str, dict[str, int]]
    by_noise: dict[str, dict[str, int]]
    slot_matches: int
    slot_total: int
    escalations_total: int
    first_audio_p50_ms: float | None
    first_audio_p95_ms: float | None
    tool_p50_ms: float | None
    tool_p95_ms: float | None
    total_duration_ms: float


class ScenarioReport(BaseModel):
    summary: ScenarioSummary
    results: list[ScenarioResult]
