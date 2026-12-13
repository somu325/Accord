"""P11-ORGS: anyone starts an organization, its admin sets up people, clients and jobs,
and the whole change flow then runs inside that organization only."""

from typing import Any

from fastapi.testclient import TestClient
from security.helpers import DEMO_SLOTS


def _create_org(client: TestClient, name: str, email: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/organizations",
        json={"organization_name": name, "your_name": "Asha Rao", "email": email},
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()["data"]
    return data


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _sign_in(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/dev-login", json={"email": email})
    assert resp.status_code == 200, resp.text
    return _auth(resp.json()["data"]["token"])


def _add(client: TestClient, admin: dict[str, str], **person: Any) -> dict[str, Any]:
    resp = client.post("/api/v1/org/people", headers=admin, json=person)
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()["data"]
    return data


def _error(resp: Any) -> str:
    return str(resp.json()["error"]["code"])


def test_a_new_organization_starts_empty_with_its_creator_as_admin(api_client: TestClient) -> None:
    org = _create_org(api_client, "Coolair Services", "  Asha@Coolair.in ")
    assert org["user"]["roles"] == ["admin"]
    assert org["user"]["email"] == "asha@coolair.in"
    assert org["organization"]["name"] == "Coolair Services"
    admin = _auth(org["token"])

    summary = api_client.get("/api/v1/org", headers=admin).json()["data"]
    assert summary["organization"]["name"] == "Coolair Services"
    assert (summary["people"], summary["clients"], summary["jobs"]) == (1, 0, 0)
    assert (summary["demo"], summary["today"]) == (False, "2026-12-07")
    assert not any(summary["setup"].values())
    assert [t["label"] for t in summary["expert_topics"]] == [
        "Refrigerant swaps",
        "Electrical panels",
    ]
    # Starts with the demo company's price list, nothing of its data.
    cards = api_client.get("/api/v1/org/price-list", headers=admin).json()["data"]["rate_cards"]
    assert {c["rate_card_id"] for c in cards} == {"RC-ELEC", "RC-HVAC"}
    assert api_client.get("/api/v1/jobs", headers=admin).json()["data"]["jobs"] == []
    assert api_client.get("/api/v1/changes", headers=admin).json()["data"]["changes"] == []

    # The creator signs back in by email, in any letter case.
    again = api_client.post("/api/v1/auth/dev-login", json={"email": "ASHA@coolair.in"})
    assert again.json()["data"]["user"]["user_id"] == org["user"]["user_id"]


def test_an_email_belongs_to_one_account_across_accord(api_client: TestClient) -> None:
    taken = api_client.post(
        "/api/v1/auth/organizations",
        json={"organization_name": "X", "your_name": "Y", "email": "yogesh@gmail.com"},
    )
    assert taken.status_code == 409
    assert _error(taken) == "EMAIL_IN_USE"
    bad = api_client.post(
        "/api/v1/auth/organizations",
        json={"organization_name": "X", "your_name": "Y", "email": "not-an-email"},
    )
    assert bad.status_code in (400, 422)

    admin = _auth(_create_org(api_client, "Coolair", "asha@coolair.in")["token"])
    dup = api_client.post(
        "/api/v1/org/people",
        headers=admin,
        json={"display_name": "Copy", "email": "IBRAHIM@gmail.com", "roles": ["worker"]},
    )
    assert dup.status_code == 409
    assert _error(dup) == "EMAIL_IN_USE"


def test_each_role_needs_what_it_decides_with(api_client: TestClient) -> None:
    admin = _auth(_create_org(api_client, "Coolair", "asha@coolair.in")["token"])

    def add(**person: Any) -> Any:
        base = {"display_name": "P", "email": "p@coolair.in"}
        return api_client.post("/api/v1/org/people", headers=admin, json=base | person)

    assert _error(add(roles=["approver"])) == "LIMIT_REQUIRED"
    assert _error(add(roles=["specialist"])) == "TOPICS_REQUIRED"
    assert _error(add(roles=["specialist"], expert_topics=["plumbing"])) == "TOPICS_REQUIRED"
    assert _error(add(roles=["customer"])) == "CLIENT_REQUIRED"
    assert _error(add(roles=["customer", "worker"])) == "CLIENT_ROLE_ALONE"
    assert _error(add(roles=["customer"], client_id="cust_sunrise")) == "CLIENT_REQUIRED"

    ok = add(
        roles=["approver", "specialist"],
        approval_limit_minor=2_500_000,
        expert_topics=["hvac.refrigerant"],
    )
    assert ok.status_code == 201, ok.text
    person = ok.json()["data"]
    assert person["approval_limit"] == {"amount_minor": 2_500_000, "currency": "INR"}
    assert person["specialist_domains"] == ["hvac.refrigerant"]


def test_an_admin_keeps_their_own_access_and_can_retire_others(api_client: TestClient) -> None:
    org = _create_org(api_client, "Coolair", "asha@coolair.in")
    admin = _auth(org["token"])
    me = org["user"]["user_id"]
    for change in ({"roles": ["worker"]}, {"active": False}):
        resp = api_client.patch(f"/api/v1/org/people/{me}", headers=admin, json=change)
        assert _error(resp) == "KEEP_OWN_ADMIN"

    tech = _add(api_client, admin, display_name="Vik", email="vik@coolair.in", roles=["worker"])
    promoted = api_client.patch(
        f"/api/v1/org/people/{tech['user_id']}",
        headers=admin,
        json={"roles": ["worker", "ops"], "display_name": "Vikram"},
    )
    assert promoted.json()["data"]["roles"] == ["worker", "ops"]
    assert promoted.json()["data"]["display_name"] == "Vikram"
    # New roles apply at once, even on a token issued before the change.
    vik = _sign_in(api_client, "vik@coolair.in")
    assert api_client.get("/api/v1/org", headers=vik).status_code == 200

    retired = api_client.patch(
        f"/api/v1/org/people/{tech['user_id']}", headers=admin, json={"active": False}
    )
    assert retired.json()["data"]["active"] is False
    assert api_client.get("/api/v1/me", headers=vik).status_code == 401
    gone = api_client.post("/api/v1/auth/dev-login", json={"email": "vik@coolair.in"})
    assert gone.status_code == 404


def test_organizations_never_see_each_other(api_client: TestClient) -> None:
    admin = _auth(_create_org(api_client, "Coolair", "asha@coolair.in")["token"])
    people = api_client.get("/api/v1/org/people", headers=admin).json()["data"]["people"]
    assert [p["email"] for p in people] == ["asha@coolair.in"]

    # The demo company's admin sees only demo people; editing a stranger is not found.
    demo_admin = _sign_in(api_client, "somureddy@gmail.com")
    demo_people = api_client.get("/api/v1/org/people", headers=demo_admin).json()["data"]
    assert "asha@coolair.in" not in {p["email"] for p in demo_people["people"]}
    stranger = api_client.patch(
        f"/api/v1/org/people/{people[0]['user_id']}", headers=demo_admin, json={"active": False}
    )
    assert stranger.status_code == 404

    # A new organization's admin cannot reset the shared demo company.
    reset = api_client.post("/api/v1/admin/test-reset", headers=admin)
    assert reset.status_code == 403
    assert _error(reset) == "RESET_DEMO_ONLY"


def test_supervisors_book_jobs_but_only_admins_manage_people(api_client: TestClient) -> None:
    admin = _auth(_create_org(api_client, "Coolair", "asha@coolair.in")["token"])
    _add(api_client, admin, display_name="Sup", email="sup@coolair.in", roles=["ops"])
    sup = _sign_in(api_client, "sup@coolair.in")
    client_resp = api_client.post(
        "/api/v1/org/clients", headers=sup, json={"name": "Lakeview Mall", "covered_units": 3}
    )
    assert client_resp.status_code == 201
    denied = api_client.post(
        "/api/v1/org/people",
        headers=sup,
        json={"display_name": "X", "email": "x@coolair.in", "roles": ["worker"]},
    )
    assert denied.status_code == 403


def test_a_new_organization_runs_a_change_from_job_to_posted(api_client: TestClient) -> None:
    """Admin sets up the team, a client and a job; then the usual flow runs end to end."""
    admin = _auth(_create_org(api_client, "Coolair", "asha@coolair.in")["token"])
    lakeview = api_client.post(
        "/api/v1/org/clients",
        headers=admin,
        json={"name": "Lakeview Mall", "plan": "hvac", "covered_units": 8},
    ).json()["data"]
    assert lakeview["agreement_id"] == "AGR-001"
    assert lakeview["plan"] == "HVAC maintenance"
    assert lakeview["covered_units"] == 8
    client_id = lakeview["client"]["customer_id"]

    tech = _add(api_client, admin, display_name="Vik", email="vik@coolair.in", roles=["worker"])
    _add(
        api_client,
        admin,
        display_name="Nadia",
        email="nadia@coolair.in",
        roles=["approver", "specialist"],
        approval_limit_minor=2_500_000,
        expert_topics=["hvac.refrigerant"],
    )
    _add(
        api_client,
        admin,
        display_name="Lakeview FM",
        email="fm@lakeview.in",
        roles=["customer"],
        client_id=client_id,
    )
    job = api_client.post(
        "/api/v1/org/jobs",
        headers=admin,
        json={"client_id": client_id, "technician_id": tech["user_id"], "visit_date": "2026-12-15"},
    )
    assert job.status_code == 201, job.text
    assert job.json()["data"]["job"]["job_id"] == "WO-1001"
    assert job.json()["data"]["technician_name"] == "Vik"
    assert job.json()["data"]["client_name"] == "Lakeview Mall"
    past = api_client.post(
        "/api/v1/org/jobs",
        headers=admin,
        json={"client_id": client_id, "technician_id": tech["user_id"], "visit_date": "2026-12-01"},
    )
    assert _error(past) == "DATE_IN_PAST"

    summary = api_client.get("/api/v1/org", headers=admin).json()["data"]
    assert all(summary["setup"].values())
    rows = api_client.get("/api/v1/org/clients", headers=admin).json()["data"]["clients"]
    assert rows[0]["contacts"] == ["Lakeview FM"]

    vik = _sign_in(api_client, "vik@coolair.in")
    nadia = _sign_in(api_client, "nadia@coolair.in")
    fm = _sign_in(api_client, "fm@lakeview.in")
    jobs = api_client.get("/api/v1/jobs", headers=vik).json()["data"]["jobs"]
    assert [j["job"]["job_id"] for j in jobs] == ["WO-1001"]
    assert jobs[0]["job"]["asset_ids"][-1] == "AC-08"
    assert [
        j["job"]["job_id"]
        for j in api_client.get("/api/v1/jobs", headers=fm).json()["data"]["jobs"]
    ] == ["WO-1001"]

    created = api_client.post(
        "/api/v1/changes", headers=vik, json={"job_id": "WO-1001", "slots": DEMO_SLOTS}
    )
    assert created.status_code == 201, created.text
    change_id = created.json()["data"]["change"]["change_id"]
    options = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=vik,
        json={"revision": 1, "user_requested_review": False},
    ).json()["data"]["options"]
    expedited = next(o for o in options if o["kind"] == "expedited")
    assert expedited["total"] == {"amount_minor": 1_150_000, "currency": "INR"}
    selected = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=vik,
        json={"revision": 1, "option_id": expedited["option_id"], "confirmed": True},
    )
    assert selected.status_code == 200, selected.text

    case = api_client.get("/api/v1/reviews", headers=nadia).json()["data"]["reviews"][0]
    decided = api_client.post(
        f"/api/v1/reviews/{case['case_id']}/decision",
        headers=nadia,
        json={"status": "accepted", "recommendation": "OK", "conditions": [], "evidence_refs": []},
    )
    assert decided.status_code == 200, decided.text
    approvals = api_client.post(
        "/api/v1/approvals",
        headers=vik,
        json={"change_id": change_id, "revision": 1, "option_id": expedited["option_id"]},
    ).json()["data"]["approvals"]
    assert sorted(a["required_role"] for a in approvals) == ["approver", "customer"]
    for approval in approvals:
        signer = fm if approval["required_role"] == "customer" else nadia
        signed = api_client.post(
            f"/api/v1/approvals/{approval['approval_id']}/decision",
            headers=signer,
            json={"decision": "approve", "option_hash": approval["option_hash"], "comment": ""},
        )
        assert signed.status_code == 200, signed.text

    posted = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=vik,
        json={"revision": 1, "option_id": expedited["option_id"]},
    )
    assert posted.status_code == 200, posted.text
    assert posted.json()["data"]["change"]["state"] == "posted"

    # The demo company never saw any of it.
    demo_admin = _sign_in(api_client, "somureddy@gmail.com")
    demo_changes = api_client.get("/api/v1/changes", headers=demo_admin).json()["data"]["changes"]
    assert change_id not in {c["change_id"] for c in demo_changes}


def test_one_tap_fills_a_new_organization_with_a_sample_team(api_client: TestClient) -> None:
    admin = _auth(_create_org(api_client, "Coolair Services", "asha@coolair.in")["token"])
    resp = api_client.post("/api/v1/org/sample-team", headers=admin)
    assert resp.status_code == 200, resp.text
    summary = resp.json()["data"]
    assert all(summary["setup"].values())
    assert (summary["people"], summary["clients"], summary["jobs"]) == (6, 1, 1)
    team = {p["display_name"]: p for p in summary["sample_people"]}
    assert list(team) == ["Yogesh", "Priya Nair", "Ibrahim", "Arjun Rao", "Sunrise Hotel FM"]
    assert team["Ibrahim"]["roles"] == ["approver", "specialist"]
    assert team["Ibrahim"]["approval_limit"]["amount_minor"] == 2_500_000
    assert team["Ibrahim"]["specialist_domains"] == ["hvac.refrigerant", "electrical.panel"]
    assert team["Arjun Rao"]["approval_limit"]["amount_minor"] == 300_000
    assert team["Sunrise Hotel FM"]["customer_id"]
    assert all(p["email"].endswith("@coolair.test") for p in team.values())

    # Running it again adds nothing.
    again = api_client.post("/api/v1/org/sample-team", headers=admin).json()["data"]
    assert (again["people"], again["clients"], again["jobs"]) == (6, 1, 1)

    # The sample people really sign in, and the technician has the job.
    yogesh = _sign_in(api_client, team["Yogesh"]["email"])
    jobs = api_client.get("/api/v1/jobs", headers=yogesh).json()["data"]["jobs"]
    assert [j["job"]["job_id"] for j in jobs] == ["WO-1001"]
    assert jobs[0]["job"]["scheduled_date"] == summary["today"]

    # Another organization with the same name gets its own addresses.
    other = _auth(_create_org(api_client, "Coolair Services", "ravi@coolair.in")["token"])
    other_team = api_client.post("/api/v1/org/sample-team", headers=other).json()["data"]
    assert {p["email"] for p in other_team["sample_people"]}.isdisjoint(
        p["email"] for p in team.values()
    )

    # Only admins, and never in the shared demo company.
    priya = _sign_in(api_client, team["Priya Nair"]["email"])
    assert api_client.post("/api/v1/org/sample-team", headers=priya).status_code == 403
    demo_admin = _sign_in(api_client, "somureddy@gmail.com")
    refused = api_client.post("/api/v1/org/sample-team", headers=demo_admin)
    assert _error(refused) == "DEMO_HAS_TEAM"
