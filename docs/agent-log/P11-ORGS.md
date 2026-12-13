# P11-ORGS — Organizations, people, clients and jobs, end to end

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p11-orgs/organizations-admin / this PR
- **Ran in parallel with:** none

## Goal
Anyone given Accord can create their own organization, set up a team, a client and a job, and test the whole
product with those people (technician → expert → client → approver → posted). The demo company stays unchanged.

## Context read
- P10-CALM and P10-NAMES logs: email sign-in and the cast.
- P10-FAST log: `off_loop`.
- DOMAIN §2, §5, §8 and §9; ARCHITECTURE §4; AGENTS §4.

## What changed
- **Before the feature:** production was still on the pre-rename build. That is why every email in the owner's
  screenshot was "not found".
  - Deployed `9230fa4` and reset production with demo tasks.
  - Sign-in now works for somureddy, yogesh, ibrahim, sunrisehotel.fm and arjun @gmail.com.
- **api:**
  - `services/org_service.py` (new): creates an organization and manages its people, clients and jobs, with
    validation and audit.
  - `api/v1/org.py` (new): the `/org` routes.
  - `seed/starter.py` (new): the starter policy, rate cards, knowledge and stock, and the HVAC/Electrical plans.
  - `api/v1/auth.py`: email sign-in goes through the directory. Adds `POST /auth/organizations`.
  - `api/v1/admin.py`: reset only in the demo tenants.
  - `domain/models.py`: `Client` and `AccountRef`.
  - `container.py`: the `clients` and `accounts` stores, and `DIRECTORY_TENANT`.
  - `auth/permissions.py`: `MANAGE_PEOPLE` and `MANAGE_JOBS`.
  - `seed/`: clients, the parameterised HVAC clauses and assets, and `index_demo_accounts`.
- **mockbiz:**
  - `POST /work-orders`;
  - `POST /schedule/slots` (opens missing slots);
  - `POST /inventory/items` (creates missing items).
  - All three are internal-caller only.
  - `adapters/mockbiz_client.py` (api side) gained the matching calls and in-memory fakes.
- **web:**
  - `features/org/api.ts` and `setup-checklist.tsx`.
  - New screens: `create-organization`, `organization` (Team tab), `person`, `new-client` and `new-job`.
  - `routes.tsx`: the Team tab is shown by role.
  - `app.tsx`: `/create` when signed out.
  - Sign-in: a "Create an organization" link; a remembered account that no longer exists is forgotten.
  - Systems: reset only in the demo company.
  - Labels: `ops` → "Supervisor".
  - `lib/money.ts`: `rupeesToMinor` and `minorToWholeRupees` (integers only).
  - `lib/dates.ts`: `formatDate`.
- **Docs:** DOMAIN §2, §5, §8 and §9; ARCHITECTURE §4 and §6; the phase-11 file; the web README.

## Interfaces created or changed
- `POST /api/v1/auth/organizations {organization_name, your_name, email}` → 201 `{token, user, organization}`.
  Dev/test only.
- `GET /api/v1/org` (summary, setup checklist, `demo`, `today`).
- `GET/POST /org/people`, `PATCH /org/people/{user_id}`.
- `GET/POST /org/clients`, `GET/POST /org/jobs`, `GET /org/price-list`.
- mockbiz: `POST /work-orders`, `POST /schedule/slots`, `POST /inventory/items`.
- `MockbizPort.create_work_order`, `ensure_schedule_slots` and `ensure_inventory`.
- New error codes:
  - `EMAIL_IN_USE`, `INVALID_EMAIL`;
  - `CLIENT_ROLE_ALONE`, `LIMIT_REQUIRED`, `TOPICS_REQUIRED`, `CLIENT_REQUIRED`, `KEEP_OWN_ADMIN`;
  - `NO_AGREEMENT`, `TECHNICIAN_REQUIRED`, `DATE_IN_PAST`;
  - `RESET_DEMO_ONLY`.

## Decisions
- **An organization is a tenant.** Every existing invariant (tenant-scoped stores, identity from the token) carries
  over unchanged.
- **A sign-in directory outside any tenant** (`_directory`) is needed because email sign-in must find the tenant
  before a token exists.
  - It stores only email → (organization, user).
  - Its field is `organization_id`, because the store rejects a `tenant_id` that differs from its partition.
  - **[deviation]** This is an exception to "every record is tenant-scoped". DOMAIN §2 and ARCHITECTURE §4 were
    updated.
- **The email is claimed last** when creating an organization, so a half-built organization is never reachable.
- **A new organization starts from the demo company's rate cards and policy.** That is what makes options, pricing
  and expert reviews work at once. Editing prices is a follow-up; the Prices tab is read-only.
- **"Supervisor" is a label** for the existing `ops` role, not a new role. Supervisors book jobs; only admins change
  people.
- **The approver limit is typed in whole rupees** and stored as paise. The conversion lives in `lib/money.ts`
  (CP-6.4).
- **Sign-in stays passwordless.** That matches the dev identity provider (ADR 5), which is fine for demos. Real
  customers need real authentication.

## Verification
- api: ruff, format and mypy clean; pytest **442 passed**, including `test_p11_organizations.py` (7 tests) and the
  new RBAC matrix rows.
- mockbiz: ruff and mypy clean; pytest **17 passed**.
- web: eslint and tsc clean; vitest **19 passed**; build OK.
- Contracts regenerated: `api.openapi.json`, `mockbiz.openapi.json`, `schema.d.ts`.
- e2e on the local compose stack (Firestore emulator, fake Gemini): **7 passed**. They include
  `organization.spec.ts`, which goes from creating an organization to a posted change through the UI, with
  screenshots 11–15.
- Needs CI `stack`: the e2e and Firestore suites.

## Handoff (for the next agents)
- New organizations: see `OrgService`. Anything new that a tenant needs to work (a store, a starter record) must be
  added in `create_organization` too, or new organizations break.
- Email sign-in goes through `container.accounts` under `DIRECTORY_TENANT`. Anything that creates a user with an
  email must also write an `AccountRef`. `OrgService.add_person` does.
- Only `t_acme` and `t_globex` can be reset (`DEMO_TENANTS`).
- The Team tab and setup checklist read `GET /org`. Its `setup` flags drive the checklist.

## Follow-ups / open questions
- Real authentication (password or OTP / Identity Platform) before any real customer.
- Price editing per organization; more plans than HVAC and Electrical.
- Changing a person's email (needs a directory move).
- The admin, ops and ledger handlers still make blocking storage calls on the event loop (from P10-FAST).
