"""Deterministic scenario evaluation runner and Markdown/JSON report writer."""

from __future__ import annotations

import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from ..adapters.mockbiz_client import FakeMockbizClient
from ..config import Settings
from ..domain.clock import FrozenClock
from ..domain.ids import SequentialIdFactory
from ..main import create_app
from .models import (
    OutcomeKind,
    ScenarioReport,
    ScenarioResult,
    ScenarioSpec,
    ScenarioStep,
    ScenarioSummary,
)


def _login_headers(client: TestClient, user_id: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/dev-login", json={"user_id": user_id})
    if resp.status_code != 200:
        raise RuntimeError(f"Login failed for {user_id}: {resp.status_code} {resp.text}")
    token = resp.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def _recv_turn_events(ws: WebSocketTestSession) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for _ in range(40):
        msg = ws.receive()
        if msg.get("bytes") is not None:
            events.append({"type": "binary", "size": len(msg["bytes"])})
            continue
        text_payload = msg.get("text")
        if not isinstance(text_payload, str):
            continue
        parsed: dict[str, Any] = json.loads(text_payload)
        events.append(parsed)
        if parsed.get("type") == "transcript" and parsed.get("role") == "assistant":
            return events
        if parsed.get("type") == "interrupted":
            return events
        if parsed.get("type") == "error":
            return events
    return events


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _score_slots(
    expected_slots: dict[str, Any], revision_payload: dict[str, Any] | None
) -> tuple[int, int]:
    if not expected_slots:
        return 0, 0
    if revision_payload is None:
        return 0, len(expected_slots)
    slots = revision_payload.get("slots", {})
    matches = 0
    total = 0
    for key, expected_val in expected_slots.items():
        total += 1
        if key == "first_item_rate_code":
            items = slots.get("items", {}).get("value") or []
            actual = items[0].get("rate_code") if items else None
            if actual == expected_val:
                matches += 1
        elif key == "first_item_quantity":
            items = slots.get("items", {}).get("value") or []
            actual = items[0].get("quantity", {}).get("value") if items else None
            if actual == expected_val:
                matches += 1
        elif key == "item_count":
            items = slots.get("items", {}).get("value") or []
            if len(items) == expected_val:
                matches += 1
        elif key == "requested_date":
            actual = slots.get("requested_date", {}).get("value")
            if actual == expected_val:
                matches += 1
        elif key == "substitution_from":
            sub = slots.get("substitution", {}).get("value") or {}
            if sub.get("from_item") == expected_val:
                matches += 1
        elif key == "substitution_to":
            sub = slots.get("substitution", {}).get("value") or {}
            if sub.get("to_item") == expected_val:
                matches += 1
    return matches, total


def _infer_outcome(
    *,
    final_state: str | None,
    denied_seen: bool,
    interrupted_only: bool,
    has_change: bool,
) -> OutcomeKind:
    if final_state in {"posted", "completed", "invoiced", "paid"}:
        return "completed"
    if final_state in {"failed", "partially_failed"}:
        return "failed"
    if final_state in {"rejected", "cancelled", "expired"}:
        return "denied"
    if denied_seen and not has_change:
        return "denied"
    if interrupted_only and not has_change:
        return "abandoned"
    if final_state in {
        "draft",
        "clarification",
        "evaluated",
        "specialist_review",
        "awaiting_authorization",
        "authorized",
    }:
        return "pending"
    if not has_change:
        return "abandoned"
    return "pending"


def _run_single_scenario(spec: ScenarioSpec, *, mode: str) -> ScenarioResult:
    start = time.perf_counter()
    # Dec 4 (Fri) + 5 business days = Dec 11 (Fri), so Yogesh's Dec 10 is expedited
    # (Dec 15 standard) and Lakshmi's Dec 12 is feasible for standard electrical work.
    clock = FrozenClock(datetime(2026, 12, 4, 4, 30, tzinfo=UTC))
    fake_mockbiz = FakeMockbizClient()
    app = create_app(
        Settings(
            accord_env="test",
            storage_backend="memory",
            gemini_mode="live" if mode == "live" else "fake",
            seed_on_startup=True,
        ),
        clock=clock,
        ids=SequentialIdFactory(),
        mockbiz=fake_mockbiz,
    )

    first_audio_ms: list[float] = []
    tool_latencies_ms: list[float] = []
    assistant_transcripts: list[str] = []
    change_id: str | None = None
    revision: int | None = None
    final_state: str | None = None
    denied_seen = False
    interrupted_only = False
    escalations = 0
    failure_reason: str | None = None
    reconcile_discrepancies: list[str] = []
    step_failed: str | None = None

    has_voice = any(s.kind == "voice_turn" for s in spec.steps)

    with TestClient(app) as client:
        worker_hdrs = _login_headers(client, spec.persona)
        ops_hdrs = _login_headers(client, "u_ops_priya")

        ws_ctx: Any = None
        ws: WebSocketTestSession | None = None
        try:
            if has_voice:
                sess_resp = client.post(
                    "/api/v1/voice/sessions",
                    headers=worker_hdrs,
                    json={
                        "job_id": spec.job_id,
                        "consent": True,
                        "language_pref": spec.language,
                    },
                )
                if sess_resp.status_code != 201:
                    denied_seen = True
                    step_failed = f"Voice session rejected: {sess_resp.status_code}"
                else:
                    ws_url = str(sess_resp.json()["data"]["ws_url"])
                    ws_ctx = client.websocket_connect(ws_url)
                    ws = ws_ctx.__enter__()
                    ready = ws.receive_json()
                    if ready.get("state") != "ready":
                        step_failed = f"Expected WS ready state, got {ready}"

            for step in spec.steps:
                if step_failed is not None:
                    break
                step_failed, updated = _execute_step(
                    step=step,
                    client=client,
                    ws=ws,
                    fake_mockbiz=fake_mockbiz,
                    worker_hdrs=worker_hdrs,
                    ops_hdrs=ops_hdrs,
                    change_id=change_id,
                    revision=revision,
                    first_audio_ms=first_audio_ms,
                    tool_latencies_ms=tool_latencies_ms,
                    assistant_transcripts=assistant_transcripts,
                    reconcile_discrepancies=reconcile_discrepancies,
                )
                if updated.get("change_id"):
                    change_id = str(updated["change_id"])
                if updated.get("revision") is not None:
                    revision = int(updated["revision"])
                if updated.get("denied"):
                    denied_seen = True
                if updated.get("interrupted"):
                    interrupted_only = True
        finally:
            if ws is not None and ws_ctx is not None:
                try:
                    ws.send_json({"type": "stop"})
                except Exception:  # noqa: S110
                    pass
                ws_ctx.__exit__(None, None, None)

        # Inspect final state directly via REST API (source of truth)
        revision_payload: dict[str, Any] | None = None
        change_detail: dict[str, Any] | None = None
        if change_id is not None:
            detail_resp = client.get(f"/api/v1/changes/{change_id}", headers=ops_hdrs)
            if detail_resp.status_code == 200:
                payload = detail_resp.json().get("data")
                if isinstance(payload, dict):
                    change_detail = payload
                    final_state = str(change_detail["change"]["state"])
                    revision = int(change_detail["change"]["current_revision"])
                    revs = change_detail.get("revisions", [])
                    if revs:
                        revision_payload = revs[-1]
                    escalations = len(change_detail.get("reviews", []))

        # Verify CP-9.5 consistency: timeline + voice transcript + mockbiz agree
        agreement_verified = True
        if spec.expected.expect_agreement_check and change_id is not None:
            tl_resp = client.get(f"/api/v1/changes/{change_id}/timeline", headers=ops_hdrs)
            if tl_resp.status_code != 200:
                agreement_verified = False
                failure_reason = f"Timeline lookup failed ({tl_resp.status_code})"
            else:
                tl_data = tl_resp.json()["data"]
                entries = tl_data.get("entries", [])
                exec_entries = [e for e in entries if e.get("kind") == "execution_action"]
                all_verified = bool(exec_entries) and all(
                    e.get("status") == "succeeded" for e in exec_entries
                )
                wo = fake_mockbiz._work_orders.get(("t_acme", spec.job_id))
                wo_bumped = wo is not None and wo.version >= 2
                voice_agrees = (not has_voice) or any(
                    "posted" in t.lower() for t in assistant_transcripts
                )
                if not (
                    final_state in {"posted", "completed", "invoiced", "paid"}
                    and all_verified
                    and wo_bumped
                ):
                    agreement_verified = False
                    failure_reason = (
                        f"CP-9.5 mismatch: final={final_state}, "
                        f"exec_entries={len(exec_entries)}, all_verified={all_verified}, "
                        f"wo_bumped={wo_bumped}"
                    )
                elif not voice_agrees:
                    agreement_verified = False
                    failure_reason = "CP-9.5 mismatch: voice transcript did not confirm posted"

        # Check expected total minor if specified
        if (
            failure_reason is None
            and spec.expected.expected_total_minor is not None
            and change_detail is not None
        ):
            selected_opt_id = change_detail["change"].get("selected_option_id")
            opts = change_detail.get("options", [])
            matched_opt = next((o for o in opts if o["option_id"] == selected_opt_id), None)
            if matched_opt is None and opts:
                matched_opt = opts[0]
            actual_minor = matched_opt["total"]["amount_minor"] if matched_opt else None
            if actual_minor != spec.expected.expected_total_minor:
                failure_reason = (
                    f"Expected total {spec.expected.expected_total_minor} minor, got {actual_minor}"
                )

    slot_matches, slot_total = _score_slots(spec.expected.expected_slots, revision_payload)
    outcome = _infer_outcome(
        final_state=final_state,
        denied_seen=denied_seen,
        interrupted_only=interrupted_only,
        has_change=change_id is not None,
    )

    # Evaluate assertions
    if step_failed is not None:
        failure_reason = step_failed
    elif outcome != spec.expected.outcome:
        failure_reason = f"Outcome mismatch: expected={spec.expected.outcome}, actual={outcome}"
    elif spec.expected.final_state is not None and final_state != spec.expected.final_state:
        failure_reason = (
            f"Final state mismatch: expected={spec.expected.final_state}, actual={final_state}"
        )
    elif (
        spec.expected.expected_revision is not None and revision != spec.expected.expected_revision
    ):
        failure_reason = (
            f"Revision mismatch: expected={spec.expected.expected_revision}, actual={revision}"
        )
    elif (
        spec.expected.expect_review_required is not None
        and (escalations > 0) != spec.expected.expect_review_required
    ):
        failure_reason = (
            f"Review escalation mismatch: expected={spec.expected.expect_review_required}, "
            f"actual_count={escalations}"
        )
    elif spec.expected.expect_blocked_unposted and (
        final_state == "posted" or len(fake_mockbiz.mutation_calls) > 0
    ):
        failure_reason = (
            f"CP-9.4 violation: blocked scenario posted or mutated mockbiz "
            f"(state={final_state}, calls={fake_mockbiz.mutation_calls})"
        )
    elif slot_total > 0 and slot_matches < slot_total:
        failure_reason = f"Slot accuracy mismatch: {slot_matches}/{slot_total}"

    duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return ScenarioResult(
        id=spec.id,
        title=spec.title,
        category=spec.category,
        language=spec.language,
        noise=spec.noise,
        passed=failure_reason is None,
        outcome=outcome,
        expected_outcome=spec.expected.outcome,
        final_state=final_state,
        expected_state=spec.expected.final_state,
        change_id=change_id,
        revision=revision,
        slot_matches=slot_matches,
        slot_total=slot_total,
        escalations=escalations,
        agreement_verified=agreement_verified,
        first_audio_ms=first_audio_ms,
        tool_latencies_ms=tool_latencies_ms,
        duration_ms=duration_ms,
        failure_reason=failure_reason,
    )


def _execute_step(
    *,
    step: ScenarioStep,
    client: TestClient,
    ws: WebSocketTestSession | None,
    fake_mockbiz: FakeMockbizClient,
    worker_hdrs: dict[str, str],
    ops_hdrs: dict[str, str],
    change_id: str | None,
    revision: int | None,
    first_audio_ms: list[float],
    tool_latencies_ms: list[float],
    assistant_transcripts: list[str],
    reconcile_discrepancies: list[str],
) -> tuple[str | None, dict[str, Any]]:
    updates: dict[str, Any] = {}

    if step.kind == "voice_turn":
        if ws is None or step.text is None:
            return "voice_turn requires active WS and text", updates
        ws.send_json({"type": "text", "text": step.text})
        events = _recv_turn_events(ws)
        for ev in events:
            ev_type = ev.get("type")
            if ev_type == "change_updated":
                updates["change_id"] = ev.get("change_id")
                updates["revision"] = ev.get("revision")
            elif ev_type == "latency":
                fa = ev.get("first_audio_ms")
                if isinstance(fa, (int, float)):
                    first_audio_ms.append(float(fa))
                tl = ev.get("tool_ms")
                if isinstance(tl, (int, float)):
                    tool_latencies_ms.append(float(tl))
            elif ev_type == "transcript" and ev.get("role") == "assistant":
                assistant_transcripts.append(str(ev.get("text", "")))
            elif ev_type == "interrupted":
                updates["interrupted"] = True
            elif ev_type == "tool_result":
                status = str(ev.get("status", ""))
                if status in {"denied", "conflict"}:
                    updates["denied"] = True
        return None, updates

    if step.kind == "rest_review":
        if change_id is None:
            return "rest_review called with no active change_id", updates
        actor = step.actor or "u_spec_anil"
        hdrs = _login_headers(client, actor)
        reviews_resp = client.get("/api/v1/reviews?status=open", headers=hdrs)
        if reviews_resp.status_code != 200:
            return f"List reviews failed: {reviews_resp.status_code}", updates
        cases = [r for r in reviews_resp.json()["data"]["reviews"] if r["change_id"] == change_id]
        if not cases:
            return f"No open review case found for {change_id}", updates
        case_id = cases[0]["case_id"]
        dec = client.post(
            f"/api/v1/reviews/{case_id}/decision",
            headers=hdrs,
            json={
                "status": step.review_status or "accepted",
                "recommendation": step.recommendation or "Cleared by specialist",
                "conditions": step.conditions,
                "evidence_refs": step.evidence_refs or ["KN-001"],
            },
        )
        expected_code = step.expect_status or 200
        if dec.status_code != expected_code:
            return f"Review decision expected {expected_code}, got {dec.status_code}: {dec.text}", (
                updates
            )
        if step.review_status == "rejected":
            updates["denied"] = True
        return None, updates

    if step.kind == "rest_approval":
        if change_id is None:
            return "rest_approval called with no active change_id", updates
        actor = step.actor or "u_cust_sunrise"
        hdrs = _login_headers(client, actor)
        detail = client.get(f"/api/v1/changes/{change_id}", headers=ops_hdrs).json()["data"]
        cur_rev = int(detail["change"]["current_revision"])
        role_filter = step.required_role or "customer"
        matching = [
            a
            for a in detail["approvals"]
            if a["revision"] == cur_rev
            and a["required_role"] == role_filter
            and a["status"] == "pending"
        ]
        if not matching:
            return f"No pending {role_filter} approval found for {change_id} rev {cur_rev}", updates
        apr = matching[0]
        dec = client.post(
            f"/api/v1/approvals/{apr['approval_id']}/decision",
            headers=hdrs,
            json={
                "decision": step.decision or "approve",
                "option_hash": apr["option_hash"],
                "comment": step.comment or "Scenario decision",
            },
        )
        expected_code = step.expect_status or 200
        if dec.status_code != expected_code:
            return (
                f"Approval decision expected {expected_code}, got {dec.status_code}: {dec.text}",
                updates,
            )
        if step.expect_error_code is not None:
            actual_err = dec.json().get("error", {}).get("code")
            if actual_err != step.expect_error_code:
                return (
                    f"Approval error expected {step.expect_error_code}, got {actual_err}",
                    updates,
                )
            updates["denied"] = True
        if step.decision == "reject":
            updates["denied"] = True
        return None, updates

    if step.kind == "rest_execute":
        if change_id is None:
            return "rest_execute called with no active change_id", updates
        detail = client.get(f"/api/v1/changes/{change_id}", headers=ops_hdrs).json()["data"]
        cur_rev = int(detail["change"]["current_revision"])
        opt_id = detail["change"].get("selected_option_id")
        if not opt_id and detail.get("options"):
            opt_id = detail["options"][0]["option_id"]
        resp = client.post(
            f"/api/v1/changes/{change_id}/execute",
            headers=worker_hdrs,
            json={"revision": cur_rev, "option_id": str(opt_id)},
        )
        expected_code = step.expect_status or 200
        if resp.status_code != expected_code:
            return f"Execute expected {expected_code}, got {resp.status_code}: {resp.text}", updates
        if resp.status_code >= 400:
            updates["denied"] = True
        return None, updates

    if step.kind == "rest_resume":
        if change_id is None:
            return "rest_resume called with no active change_id", updates
        resp = client.post(f"/api/v1/changes/{change_id}/resume", headers=ops_hdrs, json={})
        expected_code = step.expect_status or 200
        if resp.status_code != expected_code:
            return f"Resume expected {expected_code}, got {resp.status_code}: {resp.text}", updates
        return None, updates

    if step.kind == "rest_amend":
        if change_id is None:
            return "rest_amend called with no active change_id", updates
        resp = client.post(f"/api/v1/changes/{change_id}/amend", headers=ops_hdrs, json={})
        expected_code = step.expect_status or 201
        if resp.status_code != expected_code:
            return f"Amend expected {expected_code}, got {resp.status_code}: {resp.text}", updates
        new_id = resp.json()["data"]["change"]["change_id"]
        updates["change_id"] = new_id
        updates["revision"] = 1
        return None, updates

    if step.kind == "rest_reconcile":
        if change_id is None:
            return "rest_reconcile called with no active change_id", updates
        detail = client.get(f"/api/v1/changes/{change_id}", headers=ops_hdrs).json()["data"]
        job_id = str(detail["change"]["job_id"])
        if step.simulate_complete:
            r_comp = client.post(
                "/api/v1/admin/simulate/complete",
                headers=ops_hdrs,
                json={"job_id": job_id, "completed_items": []},
            )
            if r_comp.status_code != 200:
                return f"Simulate complete failed: {r_comp.status_code}", updates
        inv_id: str | None = None
        if step.simulate_invoice_minor is not None:
            r_inv = client.post(
                "/api/v1/admin/simulate/invoice",
                headers=ops_hdrs,
                json={
                    "work_order_id": job_id,
                    "billing_item_ids": [],
                    "amount_minor": step.simulate_invoice_minor,
                    "currency": "INR",
                },
            )
            if r_inv.status_code != 200:
                return f"Simulate invoice failed: {r_inv.status_code}", updates
            inv_id = str(r_inv.json()["data"]["external_id"])
        if step.simulate_payment_minor is not None and inv_id is not None:
            r_pay = client.post(
                "/api/v1/admin/simulate/payment",
                headers=ops_hdrs,
                json={
                    "invoice_id": inv_id,
                    "amount_minor": step.simulate_payment_minor,
                    "currency": "INR",
                },
            )
            if r_pay.status_code != 200:
                return f"Simulate payment failed: {r_pay.status_code}", updates
        rec = client.post(f"/api/v1/changes/{change_id}/reconcile", headers=ops_hdrs, json={})
        if rec.status_code != 200:
            return f"Reconcile failed: {rec.status_code} {rec.text}", updates
        entry = rec.json()["data"]["ledger_entry"]
        codes = [d["code"] for d in entry.get("discrepancies", [])]
        reconcile_discrepancies.extend(codes)
        if step.expect_discrepancy_code is not None and step.expect_discrepancy_code not in codes:
            return (
                f"Expected discrepancy {step.expect_discrepancy_code}, got {codes}",
                updates,
            )
        return None, updates

    if step.kind == "inject_fault":
        if step.fault_endpoint is None or step.fault_mode is None:
            return "inject_fault requires fault_endpoint and fault_mode", updates
        fake_mockbiz.inject_fault(
            step.fault_endpoint,
            mode=step.fault_mode,
            count=step.fault_count,
            commit_before_fault=step.commit_before_fault,
        )
        return None, updates

    if step.kind == "deplete_inventory":
        if step.item_id is None:
            return "deplete_inventory requires item_id", updates
        item = fake_mockbiz._inventory.get(("t_acme", step.item_id))
        if item is not None:
            fake_mockbiz._inventory[("t_acme", step.item_id)] = item.model_copy(
                update={"available": 0}
            )
        return None, updates

    if step.kind == "cross_tenant_attempt":
        actor = step.actor or "u_glx_worker"
        hdrs = _login_headers(client, actor)
        path = step.target_path or "/api/v1/jobs/WO-1001"
        resp = client.get(path, headers=hdrs)
        expected_code = step.expect_status or 404
        if resp.status_code != expected_code:
            return f"Cross-tenant {path} expected {expected_code}, got {resp.status_code}", updates
        updates["denied"] = True
        return None, updates

    return f"Unsupported step kind: {step.kind}", updates


def run_scenarios(
    specs: list[ScenarioSpec],
    *,
    mode: str = "fake",
) -> ScenarioReport:
    t0 = time.perf_counter()
    results = [_run_single_scenario(spec, mode=mode) for spec in specs]
    total_duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    by_outcome: dict[str, int] = {}
    by_language: dict[str, dict[str, int]] = {}
    by_category: dict[str, dict[str, int]] = {}
    by_noise: dict[str, dict[str, int]] = {}
    all_fa: list[float] = []
    all_tl: list[float] = []

    for r in results:
        by_outcome[r.outcome] = by_outcome.get(r.outcome, 0) + 1
        for bucket, key in (
            (by_language, r.language),
            (by_category, r.category),
            (by_noise, r.noise),
        ):
            entry = bucket.setdefault(key, {"passed": 0, "total": 0})
            entry["total"] += 1
            if r.passed:
                entry["passed"] += 1
        all_fa.extend(r.first_audio_ms)
        all_tl.extend(r.tool_latencies_ms)

    summary = ScenarioSummary(
        mode=mode,
        total=len(results),
        passed=sum(1 for r in results if r.passed),
        failed=sum(1 for r in results if not r.passed),
        by_outcome=by_outcome,
        by_language=by_language,
        by_category=by_category,
        by_noise=by_noise,
        slot_matches=sum(r.slot_matches for r in results),
        slot_total=sum(r.slot_total for r in results),
        escalations_total=sum(r.escalations for r in results),
        first_audio_p50_ms=_percentile(all_fa, 50),
        first_audio_p95_ms=_percentile(all_fa, 95),
        tool_p50_ms=_percentile(all_tl, 50),
        tool_p95_ms=_percentile(all_tl, 95),
        total_duration_ms=total_duration_ms,
    )
    return ScenarioReport(summary=summary, results=results)


def render_markdown(report: ScenarioReport) -> str:
    s = report.summary
    lines: list[str] = [
        "# Accord Scenario Evaluation Report",
        "",
        f"- **Provider mode:** `{s.mode}` "
        + (
            "(deterministic fake provider; live Gemini audio latency/WER not measured here)"
            if s.mode == "fake"
            else "(live Gemini provider)"
        ),
        f"- **Scenarios passed:** `{s.passed}/{s.total}` (`{s.failed}` failed)",
        f"- **Slot accuracy:** `{s.slot_matches}/{s.slot_total}`"
        + (f" ({(100.0 * s.slot_matches / s.slot_total):.1f}%)" if s.slot_total else " (n/a)"),
        f"- **Specialist escalations triggered:** `{s.escalations_total}`",
        f"- **First-audio latency (p50 / p95):** "
        f"`{s.first_audio_p50_ms} ms` / `{s.first_audio_p95_ms} ms`",
        f"- **Tool latency (p50 / p95):** `{s.tool_p50_ms} ms` / `{s.tool_p95_ms} ms`",
        f"- **Total suite duration:** `{s.total_duration_ms} ms`",
        "",
        "## Outcomes",
        "",
        "| Outcome | Count |",
        "|---|---|",
    ]
    for k, v in sorted(s.by_outcome.items()):
        lines.append(f"| `{k}` | {v} |")

    lines.extend(
        [
            "",
            "## Breakdown by Language",
            "",
            "| Language | Passed / Total |",
            "|---|---|",
        ]
    )
    for k, counts in sorted(s.by_language.items()):
        lines.append(f"| `{k}` | {counts['passed']}/{counts['total']} |")

    lines.extend(
        [
            "",
            "## Breakdown by Category",
            "",
            "| Category | Passed / Total |",
            "|---|---|",
        ]
    )
    for k, counts in sorted(s.by_category.items()):
        lines.append(f"| `{k}` | {counts['passed']}/{counts['total']} |")

    lines.extend(
        [
            "",
            "## Breakdown by Noise Profile (metadata in fake mode)",
            "",
            "| Noise | Passed / Total |",
            "|---|---|",
        ]
    )
    for k, counts in sorted(s.by_noise.items()):
        lines.append(f"| `{k}` | {counts['passed']}/{counts['total']} |")

    lines.extend(
        [
            "",
            "## Scenario Details",
            "",
            "| ID | Category | Lang | Noise | Outcome | State | Slots | Pass | Notes |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for r in report.results:
        slot_str = f"{r.slot_matches}/{r.slot_total}" if r.slot_total else "—"
        status_icon = "PASS" if r.passed else "FAIL"
        note = r.failure_reason or ""
        lines.append(
            f"| `{r.id}` | `{r.category}` | `{r.language}` | `{r.noise}` | "
            f"`{r.outcome}` | `{r.final_state or 'none'}` | {slot_str} | {status_icon} | {note} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report(report: ScenarioReport, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    md_path = output_dir / "report.md"
    json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return md_path, json_path
