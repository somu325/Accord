"""Voice for every role (read-only briefings), stored conversations and the per-person ledger."""

from conftest import login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient
from security.helpers import create_demo_change_to_state

from accord_api.auth import CurrentUser
from accord_api.domain.models import VoiceSessionMode
from accord_api.voice.tools import BRIEFING_VOICE_TOOLS, VoiceBridgeState, VoiceToolRegistry


def _talk(client: TestClient, headers: dict[str, str], text: str, job_id: str | None) -> str:
    body: dict[str, object] = {"consent": True, "language_pref": "en-IN"}
    if job_id is not None:
        body["job_id"] = job_id
    created = client.post("/api/v1/voice/sessions", headers=headers, json=body)
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    with client.websocket_connect(data["ws_url"]) as ws:
        assert ws.receive_json() == {"type": "state", "state": "ready"}
        ws.send_json({"type": "text", "text": text})
        said = ""
        for _ in range(30):
            msg = ws.receive()
            if msg.get("text"):
                import json

                event = json.loads(msg["text"])
                if event.get("type") == "transcript" and event.get("role") == "assistant":
                    said = str(event["text"])
                    break
        ws.send_json({"type": "stop"})
    return f"{data['session_id']}|{data['mode']}|{said}"


def test_an_approver_can_ask_by_voice_what_needs_them(api_client: TestClient) -> None:
    # Expedited is over the business threshold, so Ibrahim has a sign-off waiting.
    create_demo_change_to_state(
        api_client, target_state="awaiting_authorization", option_kind="expedited"
    )
    meera = login_headers(api_client, "u_appr_meera")

    session_id, mode, said = _talk(api_client, meera, "what needs me?", job_id=None).split("|")
    assert mode == "briefing"
    assert "sign-off" in said
    assert "₹" in said

    # The conversation is stored for the dashboard, typed and spoken turns alike.
    listed = api_client.get("/api/v1/voice/conversations", headers=meera).json()["data"]
    assert [c["session_id"] for c in listed["conversations"]] == [session_id]
    assert listed["conversations"][0]["preview"] == "what needs me?"
    assert "ticket_hash" not in listed["conversations"][0]
    detail = api_client.get(f"/api/v1/voice/conversations/{session_id}", headers=meera)
    turns = detail.json()["data"]["turns"]
    assert [t["role"] for t in turns] == ["user", "assistant"]

    # Someone else's conversation is invisible; ops sees the whole tenant.
    ravi = login_headers(api_client, "u_worker_ravi")
    assert (
        api_client.get(f"/api/v1/voice/conversations/{session_id}", headers=ravi).status_code == 404
    )
    priya = login_headers(api_client, "u_ops_priya")
    ops_list = api_client.get("/api/v1/voice/conversations", headers=priya).json()["data"]
    assert session_id in [c["session_id"] for c in ops_list["conversations"]]


def test_a_job_voice_session_needs_change_rights(api_client: TestClient) -> None:
    anil = login_headers(api_client, "u_spec_anil")
    denied = api_client.post(
        "/api/v1/voice/sessions",
        headers=anil,
        json={"job_id": "WO-1001", "consent": True},
    )
    assert denied.status_code == 403


async def test_briefings_cannot_reach_write_tools(api_client: TestClient, api_app: FastAPI) -> None:
    registry: VoiceToolRegistry = api_app.state.voice_registry
    user_model = api_app.state.container.users.get("t_acme", "u_appr_meera")
    assert user_model is not None
    user = CurrentUser(user=user_model)
    state = VoiceBridgeState(job_id=None, mode=VoiceSessionMode.BRIEFING)

    assert BRIEFING_VOICE_TOOLS == ("list_my_queue", "get_change_status", "propose_decision")
    for tool in ("create_or_revise_change", "select_option", "execute_change", "request_approval"):
        result, mutated = await registry.dispatch(
            user=user, state=state, name=tool, raw_args={}, correlation_id="c"
        )
        assert result["status"] == "denied"
        assert mutated is False

    queue, _ = await registry.dispatch(
        user=user, state=state, name="list_my_queue", raw_args={}, correlation_id="c"
    )
    assert queue["status"] == "success"


async def test_a_customer_briefing_only_reads_their_own_changes(
    api_client: TestClient, api_app: FastAPI
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    registry: VoiceToolRegistry = api_app.state.voice_registry
    greenleaf = api_app.state.container.users.get("t_acme", "u_cust_greenleaf")
    sunrise = api_app.state.container.users.get("t_acme", "u_cust_sunrise")
    assert greenleaf is not None and sunrise is not None
    state = VoiceBridgeState(job_id=None, mode=VoiceSessionMode.BRIEFING)

    other, _ = await registry.dispatch(
        user=CurrentUser(user=greenleaf),
        state=state,
        name="get_change_status",
        raw_args={"change_id": ctx["change_id"]},
        correlation_id="c",
    )
    assert other["status"] == "not_found"
    own, _ = await registry.dispatch(
        user=CurrentUser(user=sunrise),
        state=state,
        name="get_change_status",
        raw_args={"change_id": ctx["change_id"]},
        correlation_id="c",
    )
    assert own["status"] == "success"


def test_ledger_shows_each_person_only_their_changes(api_client: TestClient) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="posted")
    change_id = ctx["change_id"]

    def ledger_ids(user_id: str) -> list[str]:
        resp = api_client.get("/api/v1/ledger", headers=login_headers(api_client, user_id))
        assert resp.status_code == 200, resp.text
        return [e["change_id"] for e in resp.json()["data"]["entries"]]

    assert ledger_ids("u_ops_priya") == [change_id]
    assert ledger_ids("u_worker_ravi") == [change_id]
    assert ledger_ids("u_cust_sunrise") == [change_id]
    assert ledger_ids("u_cust_greenleaf") == []


def test_demo_tasks_reset_gives_the_four_person_cast_work(api_client: TestClient) -> None:
    admin = login_headers(api_client, "u_admin")
    res = api_client.post(
        "/api/v1/admin/test-reset",
        params={"demo_tasks": "true"},
        headers=admin,
    )
    assert res.status_code == 200, res.text
    counts = res.json()["data"]["counts"]
    assert counts["demo_changes"] == 3
    assert counts["demo_sign_offs"] == 3
    assert counts["demo_reviews"] == 1

    def pending(user_id: str) -> int:
        body = api_client.get(
            "/api/v1/approvals",
            params={"status": "pending"},
            headers=login_headers(api_client, user_id),
        ).json()
        return len(body["data"]["approvals"])

    assert pending("u_cust_sunrise") == 2
    assert pending("u_appr_meera") == 1
    assert pending("u_cust_greenleaf") == 0
    # Ibrahim is also the demo's expert: the refrigerant question goes to Ibrahim.
    reviews = api_client.get(
        "/api/v1/reviews",
        params={"status": "open"},
        headers=login_headers(api_client, "u_appr_meera"),
    ).json()["data"]["reviews"]
    assert [r["assigned_domain"] for r in reviews] == ["hvac.refrigerant"]
    ravi = login_headers(api_client, "u_worker_ravi")
    ravi_changes = api_client.get("/api/v1/changes", headers=ravi).json()["data"]["changes"]
    assert len(ravi_changes) == 3


async def test_a_spoken_decision_only_puts_a_popup_on_screen(
    api_client: TestClient, api_app: FastAPI
) -> None:
    admin = login_headers(api_client, "u_admin")
    api_client.post("/api/v1/admin/test-reset", params={"demo_tasks": "true"}, headers=admin)
    registry: VoiceToolRegistry = api_app.state.voice_registry
    state = VoiceBridgeState(job_id=None, mode=VoiceSessionMode.BRIEFING)
    meera_model = api_app.state.container.users.get("t_acme", "u_appr_meera")
    sunrise_model = api_app.state.container.users.get("t_acme", "u_cust_sunrise")
    assert meera_model is not None and sunrise_model is not None
    meera = CurrentUser(user=meera_model)

    queue, _ = await registry.dispatch(
        user=meera, state=state, name="list_my_queue", raw_args={}, correlation_id="c"
    )
    data = queue["data"]
    assert isinstance(data, dict) and isinstance(data["items"], list)
    sign_off = next(i for i in data["items"] if isinstance(i, dict) and i["kind"] == "sign_off")
    approval_id = str(sign_off["approval_id"])

    popup, mutated = await registry.dispatch(
        user=meera,
        state=state,
        name="propose_decision",
        raw_args={"item_id": approval_id, "decision": "approve"},
        correlation_id="c",
    )
    assert popup["status"] == "awaiting_tap"
    assert mutated is False
    popup_data = popup["data"]
    assert isinstance(popup_data, dict)
    prompt = popup_data["decision_prompt"]
    assert isinstance(prompt, dict)
    assert prompt["kind"] == "sign_off" and prompt["amount"] == "₹10,800"
    # Nothing was decided: the sign-off is still waiting for Ibrahim's tap.
    still = api_client.get(
        f"/api/v1/approvals/{approval_id}", headers=login_headers(api_client, "u_appr_meera")
    ).json()["data"]["approval"]
    assert still["status"] == "pending"

    wrong, _ = await registry.dispatch(
        user=meera,
        state=state,
        name="propose_decision",
        raw_args={"item_id": approval_id, "decision": "accept"},
        correlation_id="c",
    )
    assert wrong["status"] == "invalid_input"
    # Someone else's sign-off is not reachable, even with its id.
    other, _ = await registry.dispatch(
        user=CurrentUser(user=sunrise_model),
        state=state,
        name="propose_decision",
        raw_args={"item_id": approval_id, "decision": "approve"},
        correlation_id="c",
    )
    assert other["status"] == "not_found"


def test_saying_approve_puts_the_sign_off_on_screen_without_deciding(
    api_client: TestClient,
) -> None:
    admin = login_headers(api_client, "u_admin")
    api_client.post("/api/v1/admin/test-reset", params={"demo_tasks": "true"}, headers=admin)
    meera = login_headers(api_client, "u_appr_meera")

    _, mode, said = _talk(api_client, meera, "approve it", job_id=None).split("|")
    assert mode == "briefing"
    assert "Tap Yes to approve it" in said
    pending = api_client.get(
        "/api/v1/approvals", params={"status": "pending"}, headers=meera
    ).json()["data"]["approvals"]
    assert len(pending) == 1
