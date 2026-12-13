# P11-EASY — Setup a non-technical person can do in one tap

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p11-easy/sample-team / this PR
- **Ran in parallel with:** none

## Goal
After creating an organization, a non-technical person had to fill in five forms before they could try anything.
Now one tap gives them a ready team, a client and a job. The forms that remain fill in sensible values themselves.

## Context read
- The P11-ORGS log and its phase-11 section.
- DOMAIN §5.

## What changed
- **api:**
  - `services/org_service.py`:
    - `SAMPLE_TEAM`, `sample_email()`, and `OrgService.add_sample_team()`, which reuses `add_client`, `add_person`
      and `add_job`, so all the usual validation and audit apply;
    - `OrgSummary.sample_people`.
  - `api/v1/org.py`: `POST /org/sample-team` (admin).
  - Tests: a new test in `test_p11_organizations.py` and an RBAC matrix row.
- **web:**
  - `features/org/setup-checklist.tsx`: the "Just trying Accord? · Fill it in for me" card above the steps.
  - `features/org/sample-team.tsx` (new): "Try it as your team", with a Sign in button per person.
  - `screens/person-screen.tsx` defaults:
    - the email is suggested (`lib/emails.ts`);
    - an approver starts at ₹25,000;
    - an expert starts with every topic;
    - the only client is chosen already.
  - `screens/new-job-screen.tsx`: the only client and the only technician are chosen already.
  - `screens/sign-in-screen.tsx`: **bug fix.** "Continue as" signed in by `user_id`, which the server looks up only in
    the demo tenants. For anyone in a new organization it returned 404, and the device then forgot the account. It
    now signs in by the remembered email.
- **e2e:** a new one-tap test. The organization flow now checks the defaults instead of clicking the topic toggle,
  which would now untick it.
- **Docs:** DOMAIN §5, the phase-11 P11-EASY section, the web README and STATUS.

## Interfaces created or changed
- `POST /api/v1/org/sample-team` → `OrgSummary` (200). Admin only. `DEMO_HAS_TEAM` in the demo company.
- `OrgSummary.sample_people: User[]`.
- Sample emails: `<handle>.<last 4 of tenant id>@<first word of org name>.test`.

## Decisions
- **Sample people reuse the cast's names** (Yogesh, Priya Nair, Ibrahim, Arjun Rao, Sunrise Hotel FM), so demos and the
  video read the same in any organization.
- **Emails use the reserved `.test` domain**, so they never belong to a real mailbox. The tenant-id tail keeps two
  organizations with the same name apart.
- **Signing in as a sample person** is offered only for the sample team. It does exactly what typing their email on
  the sign-in screen does. People the admin adds by hand get no such button, so admins aren't nudged into using real
  colleagues' accounts.
- **The email is not suggested on free mail domains** (gmail.com and similar). A colleague's address there can't be
  guessed.
- **Repeating the sample team adds only what's missing.** A half-done setup is completed, never doubled.

## Verification
- api: ruff, format and mypy clean; pytest **444 passed**.
- web: eslint and tsc clean; vitest **22 passed** (new `lib/emails.test.ts`); build OK.
- Contracts regenerated.
- e2e on the local compose stack (Firestore emulator, fake Gemini): **8 passed**. The new screenshot is
  `16-sample-team`.

## Handoff (for the next agents)
- `OrgService.add_sample_team` is built from the public service methods. If setup gains a required step, add it there
  too, or the one-tap setup will leave the checklist unfinished.
- The sign-in screen continues by email when the device knows it. `user_id` login still finds only demo-tenant users.

## Follow-ups / open questions
- A way to remove the whole sample team in one tap. Today each sample person can be removed from Team → People.
- Real authentication before real customers, as for P11-ORGS.
