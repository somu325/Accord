# Phase 11 — Organizations: admins set up their own team, clients and jobs

**Goal:** anyone trying Accord can start their own organization and test the whole product with their own people.
The steps are: create an organization → add a technician, a supervisor, an approver, an expert and a client contact
→ add a client → book a job. Then the technician talks through a change, the expert answers, the client and the
approver sign, and the change posts. Nothing about the demo company changes.
Spec refs: [PRODUCT_SPEC](../PRODUCT_SPEC.md) roles and approvals. The safety invariants in
[AGENTS.md §4](../../AGENTS.md) apply unchanged.

---

## P11-ORGS — Organizations, people, clients and jobs, end to end
- **Depends on:** P10-FAST
- **Touches:**
  - api: `services/org_service.py`, `api/v1/org.py`, `api/v1/auth.py`, `api/v1/admin.py`, `seed/**`,
    `domain/models.py`, `repositories/interfaces.py`, `container.py`, `auth/permissions.py`,
    `adapters/mockbiz_client.py`;
  - mockbiz: `api/work_orders.py`, `api/schedule.py`, `api/inventory.py`;
  - web: `features/org/**` and the new screens, plus `routes.tsx`, `app.tsx`, the app shell, sign-in, home,
    profile and systems screens, and `lib/{money,dates,labels}.ts`;
  - contracts and docs.

**Scope**
1. **Sign-in directory.** Store one `AccountRef {email → organization, user}` per account. Dev-login by email finds
   the account through it, in any organization. Index the seeded users on startup.
2. **Create an organization** (`POST /auth/organizations`, public in dev/test, like dev-login).
   - Create a new tenant with the starter policy, rate cards, knowledge and stock.
   - The creator becomes its admin and is signed in at once. One email belongs to one account.
3. **People** (admin). Add people with one or more roles:
   - Technician (`worker`) and Supervisor (`ops`).
   - Approver, with a sign-off limit in whole rupees, stored as paise.
   - Expert (`specialist`), with topics taken from the policy's mandatory review topics.
   - Client contact (`customer`): one client only, and no staff roles.
   - Administrator.

   An admin can also rename people, change their roles, and remove or give back access. An admin can't remove their
   own admin access, and can't change an email.
4. **Clients** (admin, supervisor). A client has a name and a plan: HVAC, with the units covered, or Electrical.
   Adding a client creates its agreement from that plan, on the organization's rate cards.
5. **Jobs** (admin, supervisor). Choose a client, a technician and a visit date (today or later). This creates a
   mockbiz work order. Adding a technician also opens their calendar for 60 days, so options can be scheduled.
6. **Web.**
   - `/create`, linked from sign-in.
   - A Team tab for admins and supervisors, with People · Clients · Jobs · Prices.
   - Add-person, add-client and book-job screens.
   - A setup checklist on the admin's Home.
   - `ops` is shown as "Supervisor".
   - Workspace reset is offered only in the demo company.
7. **Guard the demo reset.** `test-reset` works only in `t_acme` and `t_globex`; elsewhere it returns `RESET_DEMO_ONLY`.

**Acceptance**
- A new organization's admin can set up a team, a client and a job with no help. Its technician can then take a change
  to `posted`, through the expert review, the client's sign-off and the approver's sign-off.
- Organizations can't see each other's people, clients, jobs or changes.
- Only admins change people. Supervisors add clients and book jobs. Nobody else does either.
- Money stays integer paise end to end, including the approver limit typed in rupees.
- Every organization change is audited.

**Checkpoints**
- CP-11.1 api tests: creation, unique email, role validation, admin self-protection, retiring people, isolation,
  the reset guard, supervisor permissions, and a full new-organization flow to `posted`.
- CP-11.2 The RBAC route matrix covers the new mutating routes.
- CP-11.3 mockbiz tests: new work orders, schedule slots, starter stock.
- CP-11.4 e2e `organization.spec.ts`: the whole flow through the UI (verified by CI: stack).

## Implementation notes
- The directory is the only record outside a tenant. It holds only `email → (organization, user)`; see
  ARCHITECTURE §4 "Organizations and sign-in".
- Sign-in stays passwordless (the dev identity provider, ADR 5). Real authentication is needed before real customers.

---

## P11-EASY — Setup a non-technical person can do in one tap
- **Depends on:** P11-ORGS
- **Touches:** `services/org_service.py`, `api/v1/org.py`, the org tests, `features/org/**`, `screens/{person,new-job,sign-in,home}-screen.tsx`, `lib/emails.ts`, `e2e/organization.spec.ts`, contracts, docs

**Scope**
1. **Fill it in for me.** One button on the admin's setup checklist adds a sample team, a client and a job.
   - It adds a technician, a supervisor, an approver who is also the expert, a junior approver and a client contact.
   - The admin can try every role at once. Repeating it adds only what's missing.
2. **Try it as your team.** The admin's Home lists the sample people, each with a **Sign in** button. The admin comes
   back with Profile → Switch account → Continue as.
3. **Smart defaults when setting up by hand:**
   - the email is suggested from the name and the admin's company domain (not on free mail services);
   - an approver starts at ₹25,000;
   - an expert starts with every topic;
   - with one client, the client contact and the job's client are already chosen, and so is the job's technician
     when there is only one.
4. **Fix:** "Continue as" signs in by email, so it works for people in any organization, not only the demo company.

**Checkpoints**
- CP-11.5 API test: the sample team is complete, repeatable, unique per organization, admin-only, and refused in the
  demo company.
- CP-11.6 e2e: one tap → sign in as the technician (job waiting) → Continue as the admin. Also the defaults in the
  organization flow (verified by CI: stack).
