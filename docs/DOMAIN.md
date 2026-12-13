# Accord — Domain Model, Contracts and Seed Data

Binding for implementation. When code must deviate, update this file in the same PR.
Product background: [PRODUCT_SPEC.md](PRODUCT_SPEC.md) §03–§11.

---

## 1. Conventions

| Concern | Rule |
|---|---|
| IDs | String with type prefix + ULID: `chg_01J…`, `rev_…`, `opt_…`, `rvw_…`, `apr_…`, `act_…`, `aud_…`, `vss_…`. Seed data uses readable fixed IDs (see §8). |
| Money | `{"amount_minor": int, "currency": "INR"}`; arithmetic only within one currency; percentages as integer basis points (`2500` = 25%), rounding **half-up to the minor unit, once, at the end** of each line calculation. |
| Time | RFC 3339 UTC in APIs/storage (`2026-12-10T04:30:00Z`); entities with local meaning also store `time_zone` (IANA, e.g. `Asia/Kolkata`). |
| Quantities | `{"value": int, "unit": "unit" \| "kg" \| "hour" \| "visit" \| "piece"}`; no floats (use smallest unit). |
| Versions | Every mutable stored record has `version: int` (starts 1, +1 per write; compare-and-set on update). |
| Tenancy | Every stored record has `tenant_id`; every query filters by it. |
| Firestore layout | `tenants/{tenant_id}/{collection}/{id}` (subcollections per tenant) — makes cross-tenant reads structurally impossible. Audit: `tenants/{t}/audit_events/{id}`. |

## 2. Entities (api)

Field lists are minimums; implement as Pydantic v2 models in `domain/models.py`.

**Tenant** `tenant_id, name, currency, time_zone, active`

**User** `user_id, tenant_id, display_name, roles: [worker|customer|specialist|approver|ops|admin], languages: [bcp47], specialist_domains: [str], approval_limit: Money|None, customer_id: str|None, active, email: str|None` (work email, used only to find the account at sign-in)

**Client** `customer_id, tenant_id, name` — a business the organization works for. Each has one agreement, created
from a plan when the client is added (P11).

**AccountRef** `email, organization_id, user_id` — the sign-in directory: which organization and account a work
email belongs to. It is the one record kept outside any tenant (reserved partition `_directory`, keyed by the
normalized email) because sign-in has to find the organization before there is a token. It holds no business data;
everything it points to is read tenant-scoped. An email can belong to only one account.

**Agreement** `agreement_id, tenant_id, customer_id, title, current_version: int`
**AgreementVersion** `agreement_id, version, effective_from, effective_to|None, currency, time_zone, clauses: [Clause], covered_assets: [Asset], rate_card_id, rate_card_version, status: active|superseded`
**Clause** `clause_id, kind: scope|included|billable|schedule|restriction|approval, text, structured: dict` — `structured` carries machine-readable facts (e.g. `{"included_services": ["filter_clean"]}`); `text` is shown to humans and cited, **never** used as instructions.
**Asset** `asset_id, kind, label, attributes: dict` (e.g. `{"refrigerant": "R-22"}`)

**RateCard** `rate_card_id, version, currency, lines: [RateLine]`
**RateLine** `code, description, unit, price: Money, labour_hours_per_unit: int (minutes), expedite_eligible: bool`

**Policy** `tenant_id, version, customer_approval_required_for_billable: bool, business_approval_threshold: Money, expedite_surcharge_bp: int, standard_lead_time_business_days: int, approval_ttl_hours: int, mandatory_review_topics: [str]`

**KnowledgeItem** (reviewed domain knowledge) `knowledge_id, topic, statement, structured: dict, author, version, applies_to: dict, effective_from, limitations, status: published|revoked`
**CompatibilityRule** `from_item, to_item, verdict: compatible|requires_specialist|prohibited, knowledge_id`

**Change** `change_id, tenant_id, agreement_id, agreement_version, job_id, state, current_revision: int, selected_option_id|None, created_by, created_at, amends_change_id|None, version`
**ChangeRevision** `revision, change_id, base_revision|None, slots: ChangeSlots, classification|None, issues: [Issue], created_by, created_at, reason: initial|correction|clarification|specialist_more_info`
**ChangeSlots** — each slot is `{"value": …|None, "status": "unset"|"proposed"|"confirmed", "source": "voice"|"manual"|"system"}`:
`change_type (addition|reduction|substitution|schedule|entitlement|unexpected|commercial_exception), items: [{rate_code|None, description, quantity, asset_ids}], requested_date, substitution: {from_item, to_item}|None, notes`
Required slots depend on the change type. Every draft needs `change_type`. Additions and reductions also need a
nonempty `items` list, schedule changes need `requested_date`, and substitutions need `substitution`.
Notes are optional. Requested and scheduled dates are calendar dates.

**Classification** `verdict: included|billable|uncertain|prohibited, reasons: [str], citations: [{agreement_id, version, clause_id}]`

**Option** `option_id, change_id, revision, kind: status_quo|standard|expedited|substitution|alternative, lines: [{code, description, quantity, unit_price, amount}], total: Money, labour_minutes, scheduled_date|None, feasibility: feasible|infeasible|unknown, assumptions: [str], missing: [str], requires_specialist: bool, option_hash`
`option_hash = sha256(canonical_json({change_id, revision, kind, lines, total, scheduled_date}))` (keys sorted, no whitespace).

**SpecialistCase** `case_id, change_id, revision, topic, question, evidence: [ref], clause_refs, options_ref, missing_facts, assigned_domain, assigned_to|None, status: open|accepted|rejected|more_info|invalidated, decision: {recommendation, conditions: [str], evidence_refs, decided_by, decided_at}|None, version`

**ApprovalRequest** `approval_id, change_id, revision, option_id, option_hash, required_role: customer|approver, status: pending|approved|rejected|clarification_requested|expired|invalidated, decided_by|None, decided_at|None, expires_at, version`

**ExecutionAction** `action_id, change_id, revision, step: int, type: update_work_order|reserve_inventory|reserve_schedule|create_billing_item, idempotency_key, request: dict, status: pending|sent|succeeded|failed|unknown, external_id|None, result: dict|None, error|None, attempts, latency_ms`
`idempotency_key = f"{change_id}:{revision}:{option_id}:{type}:{step}"`

**LedgerEntry** `change_id, approved_amount, completed: bool, invoiced_amount|None, paid_amount|None, discrepancies: [{code, detail}], reconciliation_state: open|matched|discrepancy`

**AuditEvent** (append-only) `event_id, tenant_id, actor_id, actor_role, event_type, change_id|None, revision|None, correlation_id, at, details (redacted), latency_ms|None`

**VoiceSession** `session_id, tenant_id, user_id, job_id, consent_at, language_pref, status: open|closed, ticket_hash, ticket_expires_at, metrics: [{turn, first_audio_ms, tool_ms}]`

## 3. Change state machine

```
draft ─► clarification ─► evaluated ─► awaiting_authorization ─► authorized ─► executing ─► posted ─► completed ─► invoiced ─► reconciled
                             │   ▲
                             ▼   │ accepted
                       specialist_review
          evaluated ──(no approval required: included work, worker confirmed)──► authorized
```

| From | Allowed to | Trigger |
|---|---|---|
| draft | clarification, evaluated, cancelled | evaluate (missing required slots → clarification) |
| clarification | evaluated, draft*, cancelled | slots filled / revision |
| evaluated | specialist_review, awaiting_authorization, authorized, rejected, draft*, cancelled | review required / approval requested / no approval required + worker confirmation / prohibited |
| specialist_review | evaluated, clarification, rejected, draft*, cancelled | accepted (review satisfied → back to evaluated; approvals are then requested) / more_info / rejected |
| awaiting_authorization | authorized, rejected, expired, draft*, cancelled | all approvals granted / any rejection / ttl |
| authorized | executing, expired, draft*, cancelled | execute / ttl |
| executing | posted, partially_failed, failed | journal outcome |
| partially_failed | executing, posted | resume/retry |
| failed | executing, cancelled | retry / give up |
| posted | completed | completion event (amendments create a **new** Change with `amends_change_id`) |
| completed | invoiced | invoice event |
| invoiced | reconciled | reconciliation matched |
| expired | draft* | revise / re-request |
| rejected, cancelled, reconciled | — | terminal |

`draft*` = a **new revision** is created; all reviews and approvals of older revisions become `invalidated`,
`selected_option_id` is cleared. Revisions are impossible from `executing` onward.

## 4. Policy rules (deterministic, `domain/policy.py`, `domain/escalation.py`)

**Classification** (`domain/entitlement.py`), first match wins:
1. Requested item/action hits a `restriction` clause marked `prohibited` → `prohibited`.
2. Every requested item is in the agreement's `included` structured list and within covered assets/quantities → `included`.
3. Every requested item maps to a `billable` rate line → `billable`.
4. Otherwise → `uncertain` (with reasons; never guessed).

**Specialist review is mandatory when any is true** (overrides model confidence):
substitution with `CompatibilityRule.verdict = requires_specialist`; topic in `Policy.mandatory_review_topics`;
classification `uncertain`; conflicting knowledge items; asset attribute flagged `safety_sensitive`;
user explicitly asks for a specialist. `prohibited` compatibility → option infeasible, not reviewable.

**Approvals required** for the selected option:
- total = 0 and classification `included` → none (worker read-back confirmation only).
- billable and `customer_approval_required_for_billable` → one `customer` approval (customer user whose `customer_id` = agreement's).
- total ≥ `business_approval_threshold` or any discount/commercial exception → one `approver` approval with `approval_limit ≥ total`.
- requester can never approve their own change; approver must be in the same tenant.

**Pricing** (`domain/pricing.py`): line = unit_price × qty; expedited options add `expedite_surcharge_bp` on lines whose rate line is `expedite_eligible` (as a separate surcharge line);
date feasibility from mockbiz schedule slots; inventory from mockbiz stock. Anything unavailable → `feasibility=unknown` + `missing`.

## 5. REST API (api, prefix `/api/v1`)

| Method & path | Role(s) | Purpose |
|---|---|---|
| POST `/auth/dev-login` `{email}` or `{user_id}` (exactly one) | public (dev/test only) | returns JWT + the user with roles from their account; email match ignores case and spaces; unknown email → 404 `ACCOUNT_NOT_FOUND`; 404 in prod |
| POST `/auth/organizations` `{organization_name, your_name, email}` | public (dev/test only) | creates a new organization (tenant) with the starter policy, rate cards and knowledge, and its first admin; returns `{token, user, organization}` (201); email already used → 409 `EMAIL_IN_USE` |
| GET `/auth/dev-users` | public (dev/test only) | seeded users for login picker |
| GET `/me` | any | current user |
| GET `/jobs` / `/jobs/{id}` | worker, ops | jobs (via mockbiz work orders) linked to agreements |
| GET `/agreements` / `/agreements/{id}` | any (customer: own only) | current version + clauses |
| POST `/changes` | worker, ops | create change (revision 1) from job + slots |
| POST `/changes/{id}/revisions` `{base_revision, slots, reason}` | worker, ops | new revision; 409 stale_version if base ≠ current |
| GET `/changes` `?state=&job_id=` / `/changes/{id}` | worker, ops, specialist, approver | state, revisions, options, pending items |
| POST `/changes/{id}/evaluate` `{revision}` | worker, ops | classification, options, review requirement |
| POST `/changes/{id}/select-option` `{revision, option_id, confirmed: bool}` | worker, ops | records selection; returns read-back text |
| POST `/reviews` `{change_id, revision, topic, question}` | worker, ops | open specialist case (auto-created when mandatory) |
| GET `/reviews?status=open` / `/reviews/{id}` | specialist (domain match), ops | queue / detail |
| POST `/reviews/{id}/decision` `{status, recommendation, conditions, evidence_refs}` | specialist | decision |
| POST `/approvals` `{change_id, revision, option_id}` | worker, ops | creates required approval requests |
| GET `/approvals?status=pending` / `/approvals/{id}` | customer (own), approver | queue / detail |
| POST `/approvals/{id}/decision` `{decision: approve\|reject\|clarify, option_hash, comment}` | customer, approver | must echo `option_hash` |
| POST `/changes/{id}/execute` `{revision, option_id}` | worker, ops | gated execution |
| POST `/changes/{id}/resume` | ops | retry failed/unknown actions with same keys |
| GET `/changes/{id}/timeline` | worker, ops, approver | audit + actions merged |
| POST `/changes/{id}/amend` | ops | new change linked to posted one |
| POST `/changes/{id}/reconcile` | ops | completion/invoice/payment matching |
| GET `/ops/summary` `/ops/exceptions` `/ops/ledger` `/ops/metrics` | ops, admin | dashboard |
| POST `/voice/sessions` `{job_id?, consent: true, language_pref}` | everyone (with `job_id`: worker, ops) | session + one-time WS ticket; no `job_id` = read-only **briefing** session |
| WS `/voice/sessions/{id}/stream?ticket=` | session owner | audio + events; the transcript is stored on close |
| GET `/voice/conversations`, `/voice/conversations/{id}` | everyone | own transcripts; ops/admin see the whole tenant |
| GET `/ledger` | everyone | approved / invoiced / paid for the changes this person can see (ops/admin: all); posted but unreconciled changes appear as `open` rows |
| GET `/org` | ops, admin | organization summary: counts, setup checklist, whether it is a demo tenant, today's date |
| GET `/org/people`, POST `/org/people`, PATCH `/org/people/{user_id}` | read: ops, admin · write: admin | the team; add a person with roles, approver limit, expert topics, or the client they sign off for; `active: false` removes access. Codes: `CLIENT_ROLE_ALONE`, `LIMIT_REQUIRED`, `TOPICS_REQUIRED`, `CLIENT_REQUIRED`, `KEEP_OWN_ADMIN`, `EMAIL_IN_USE` |
| POST `/org/sample-team` | admin | one tap: adds a ready team (Yogesh technician, Priya Nair supervisor, Ibrahim approver ₹25,000 + expert in every topic, Arjun Rao approver ₹3,000, Sunrise Hotel FM client contact), the client Sunrise Hotel (HVAC, 10 units) and a job for today. Adds only what is missing, so it is safe to repeat. Sample emails are `<handle>.<last 4 of tenant id>@<first word of org name>.test`. Returns the summary, whose `sample_people` lists them. Demo company → `DEMO_HAS_TEAM` |
| GET/POST `/org/clients` `{name, plan: hvac\|electrical, covered_units}` | ops, admin | clients; adding one creates its agreement (AGR-001 …) from the plan |
| GET/POST `/org/jobs` `{client_id, technician_id, visit_date, notes}` | ops, admin | jobs (mockbiz work orders WO-1001 …); codes `NO_AGREEMENT`, `TECHNICIAN_REQUIRED`, `DATE_IN_PAST` |
| GET `/org/price-list` | ops, admin | the organization's current rate cards (read-only) |
| GET `/health`, `/health/ready`, `/api/v1/health` | public | liveness/readiness |

**mockbiz** (no prefix): `GET /work-orders`, `GET/PATCH /work-orders/{id}` (`expected_version`),
`POST /work-orders/{id}/complete`, `GET /inventory`, `POST /inventory/reservations`,
`GET /schedule/slots`, `POST /schedule/reservations`, `POST /billing/items` (draft, not charged),
`POST /billing/invoices`, `POST /billing/payments`, `GET /actions/{idempotency_key}`,
`POST /admin/faults`, `POST /admin/reset`, `GET /health`.
Organization setup (P11, internal caller only): `POST /work-orders` (new job), `POST /schedule/slots`
(open a technician's calendar), `POST /inventory/items` (starter stock; creates only missing items). Every mutation requires header `Idempotency-Key`;
a repeated key returns the original result with `200` and header `Idempotent-Replay: true`.

## 6. Error contract

Every api response body:

```json
{
  "status": "success | pending | denied | stale_version | invalid_input | not_found | unavailable | partial_failure",
  "data": { },
  "error": { "code": "APPROVAL_STALE", "message": "Safe, user-facing explanation.", "next_action": "Re-request approval for revision 3." },
  "correlation_id": "c0ffee…"
}
```

| status | HTTP | retryable |
|---|---|---|
| success | 200 / 201 | – |
| pending | 202 | poll |
| denied | 403 (401 if unauthenticated) | no |
| not_found | 404 (also used for other-tenant resources — never reveal existence) | no |
| stale_version | 409 | after re-read |
| invalid_input | 422 | no |
| unavailable | 503 | yes, same idempotency key |
| partial_failure | 207 | via `/resume` |

The voice model receives the same envelope as tool result and must never describe `pending`, `partial_failure`
or `unavailable` as done.

## 7. Voice tool allowlist

Only these tools are declared to the Live model. Handlers call the same services as REST, as the session user.

| Tool | Maps to | Notes |
|---|---|---|
| `get_job_context` | GET jobs/{id} + agreement | session job only; a job call already starts with the job's assets and rate-card codes (no prices) in its prompt |
| `get_agreement` | GET agreements/{id} | relevant clauses only |
| `propose_change_record` | — | asks user "shall I open a change?"; returns `needs_user_confirmation` (F03) |
| `create_or_revise_change` | POST changes / revisions | slots from speech start `proposed`; `confirmed` only after read-back |
| `evaluate_options` | POST evaluate | |
| `select_option` | POST select-option | requires `confirmed=true` after spoken read-back |
| `request_specialist` | POST reviews | |
| `request_approval` | POST approvals | |
| `execute_change` | POST execute | server re-checks `authorized` |
| `get_change_status` | GET changes/{id} | |

Briefing sessions (no job) declare three tools, none of which writes:

| Tool | Maps to | Notes |
|---|---|---|
| `list_my_queue` | GET jobs / approvals / reviews / changes for the caller | role-aware: assigned jobs, pending sign-offs, open expert questions, own active changes; returns a `spoken_summary` |
| `get_change_status` | GET changes/{id} | a customer only reaches changes they have a sign-off on |
| `propose_decision` | — (no write) | `item_id` from `list_my_queue` + `decision` (sign-off: approve/reject; question: accept/reject/more_info). Validates the item is waiting for the caller and returns `status: awaiting_tap` with a `decision_prompt`; the web app shows it as a popup whose "Yes, approve/accept…" tap calls the normal decision endpoint |

Never declared: review decisions, approval decisions, admin, reconciliation, any raw data access.

## 8. Seed data (canonical — both apps must match these IDs)

Currency `INR` (paise), time zone `Asia/Kolkata`. "Today" for tests = frozen clock `2026-12-07T04:30:00Z`.

**Tenants:** `t_acme` "Acme Field Services" · `t_globex` "Globex Facilities" (cross-tenant tests)

**Users (t_acme):**
| user_id | name | roles | extra |
|---|---|---|---|
| u_worker_ravi | Yogesh | worker | languages hi-IN, en-IN |
| u_worker_lakshmi | Lakshmi Reddy | worker | te-IN, en-IN |
| u_spec_anil | Anil Sharma | specialist | domains `hvac.refrigerant`, `hvac.electrical` |
| u_spec_sara | Sara Thomas | specialist | domains `electrical.panel` |
| u_appr_meera | Ibrahim | approver + specialist | limit ₹25,000 (2500000); domains `hvac.refrigerant`, `electrical.panel` (the demo's expert) |
| u_appr_junior | Arjun Rao | approver | limit ₹3,000 (300000) |
| u_cust_sunrise | Sunrise Hotel FM | customer | customer_id `cust_sunrise` |
| u_cust_greenleaf | GreenLeaf Office Admin | customer | customer_id `cust_greenleaf` |
| u_ops_priya | Priya Nair | ops | |
| u_admin | Somureddy | admin | |

**Users (t_globex):** `u_glx_worker` (worker), `u_glx_approver` (approver, limit ₹1,00,000)

**Policy (t_acme v1):** customer approval for billable = true; business approval threshold ₹10,000 (1000000);
expedite surcharge 2500 bp (25%) on expedite-eligible lines; standard lead time 5 business days; approval TTL 24 h;
mandatory review topics `hvac.refrigerant`, `electrical.panel`.

**AGR-001** Sunrise Hotel — HVAC Annual Maintenance, customer `cust_sunrise`, version 2 active (v1 superseded), rate card `RC-HVAC` v3
- covered assets: `AC-01`…`AC-10` split units (AC-07 attribute `refrigerant: R-22`, others `R-410A`)
- C1 scope: quarterly preventive maintenance of the 10 covered units
- C2 included: `filter_clean`, `pressure_check` for covered units
- C3 billable: `svc_extra_unit` ₹1,800/unit (90 labour minutes, expedite-eligible), `gas_topup` ₹2,500/unit (30 min, not expedite-eligible)
- C4 schedule: standard lead time 5 business days; expedite within 48 h allowed with surcharge
- C5 restriction: refrigerant substitution requires certified specialist review (`hvac.refrigerant`)
- C6 approval: billable changes need customer approval; ≥ ₹10,000 also business approval

**AGR-002** GreenLeaf Office — Electrical & IT Maintenance, customer `cust_greenleaf`, v1, rate card `RC-ELEC` v1
- included: `monthly_inspection`; billable: `socket_install` ₹900/piece (45 min)
- restriction: distribution panel upgrade → `electrical.panel` mandatory review; live-line work → prohibited

**AGR-GLX-001** (t_globex) generic maintenance — used only to prove cross-tenant isolation.

**Knowledge / compatibility:** `R-22 → R-410A` requires_specialist (KN-001 "retrofit needed: oil + seals");
`R-410A → R-32` prohibited without equipment change (KN-002); `R-410A → R-410A` compatible.

**mockbiz seed (project accord-mockbiz):**
- Work orders: `WO-1001` (t_acme, AGR-001, 10 units, scheduled 2026-12-15, assigned u_worker_ravi, version 1);
  `WO-2001` (t_acme, AGR-002, scheduled 2026-12-12, assigned u_worker_lakshmi); `WO-GLX-1` (t_globex)
- Inventory (t_acme): `filter-std` 40 piece, `ref-r410a` 12000 g, `ref-r32` 0 g, `socket-6a` 25 piece
- Schedule slots: u_worker_ravi free on 2026-12-09, 2026-12-10, 2026-12-15, 2026-12-16 (4 h each);
  u_worker_lakshmi free 2026-12-12 to 2026-12-15

**Demo scenario (P9):** at WO-1001 the hotel asks for 3 → *corrected to 4* extra units (banquet hall AC-B1..B4, one R-22)
serviced and the visit moved to 2026-12-10. Expected options: status quo; standard (2026-12-15) ₹7,200 + gas top-up ₹2,500 = ₹9,700;
expedited (2026-12-10) surcharge 25% of ₹7,200 = ₹1,800 → ₹7,200 + ₹1,800 + ₹2,500 = ₹11,500 (≥ ₹10,000 ⇒ customer **and** business approval).
R-22 top-up with R-410A ⇒ mandatory `hvac.refrigerant` review by u_spec_anil.
Blocked path: u_appr_junior (limit ₹3,000) tries to approve ₹11,500 → `denied`, nothing posted.

**Demo cast (P10):** the story uses four accounts: Yogesh (worker, `yogesh@gmail.com`), Sunrise Hotel FM (client,
`sunrisehotel.fm@gmail.com`), Ibrahim (approver and expert, `ibrahim@gmail.com`) and Somureddy (admin, `somureddy@gmail.com`).
The sign-in screen lists nobody: people sign in with their work email (every seeded user has a mock one, `<name>@gmail.com`; Accord never sends mail),
and what the app shows follows the roles on that account. Accounts used before on the device are offered as
"Continue as …".

**Demo tasks (P10):** `POST /api/v1/admin/test-reset?demo_tasks=true` also puts work in flight on WO-1001, created
through the normal services as Yogesh: 1 extra unit ₹1,800 (Sunrise signs), 6 extra units ₹10,800 (Sunrise **and**
Ibrahim sign), and an R-22 → R-410A top-up on AC-07 waiting on Ibrahim's `hvac.refrigerant` review. Use the plain reset
for the scripted video story. The voice `list_my_queue` tool also lists a worker's assigned jobs (`kind: my_job`).

**Clients (t_acme):** `cust_sunrise` "Sunrise Hotel", `cust_greenleaf` "GreenLeaf Office"; (t_globex) `cust_globex`
"Globex Facilities". Every seeded user is also written to the sign-in directory on startup.

**New organizations (P11):** anyone can create one from the sign-in screen ("Create an organization"). It becomes a
new tenant `t_…` with:
- a copy of the demo company's policy (v1), rate cards `RC-HVAC` v3 and `RC-ELEC` v1, and knowledge KN-001/KN-002;
- the starter stock in mockbiz (same items as t_acme);
- its creator as the only admin.

The admin then adds people, clients (each gets `AGR-00n` from the HVAC or Electrical plan; HVAC covers `AC-01`…`AC-NN`,
AC-07 on R-22 when there are at least 7) and jobs (`WO-1001`…). Adding a technician opens their calendar for the next
60 days (4 h a day). Only `t_acme` and `t_globex` can be reset (`RESET_DEMO_ONLY` elsewhere).

## 9. Permission matrix (`auth/permissions.py`)

| Permission | worker | customer | specialist | approver | ops | admin |
|---|---|---|---|---|---|---|
| read agreements/jobs | ✓ | own | ✓ | ✓ | ✓ | ✓ |
| create/revise/evaluate/select change | ✓ | | | | ✓ | |
| open review / request approval | ✓ | | | | ✓ | |
| decide review | | | ✓ (domain) | | | |
| decide approval | | ✓ (own, customer-type) | | ✓ (≤ limit, approver-type) | | |
| execute / resume | ✓ (execute) | | | | ✓ | |
| reconcile / amend / ops dashboards | | | | | ✓ | ✓ |
| voice session about a job | ✓ | | | | ✓ | |
| voice briefing, own transcripts, own ledger | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| admin/seed/reset (non-prod; reset only in the demo tenants) | | | | | | ✓ |
| add clients, book jobs (`manage_jobs`) | | | | | ✓ | ✓ |
| add or change people (`manage_people`) | | | | | | ✓ |

In the app, `ops` is shown as **Supervisor**.
