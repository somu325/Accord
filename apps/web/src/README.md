# apps/web/src — where things live

The app is three tabs (four for admins and supervisors) and the screens you open from them. Every screen is one file in
`screens/`, and every route is one line in [`routes.tsx`](routes.tsx).

```
            ┌──────────── bottom tab bar ────────────┐
            Profile            Home             Dashboard
           /profile              /               /dashboard
               │                 │                    │
       who you are,     Start talking + your     changes, conversations,
       language,           tasks │               money (ledger, speed)
       switch account            │
                                 ├─ sign-off card   → /sign-offs/:id   (customer, approver)
                                 ├─ question card   → /questions/:id   (expert)
                                 ├─ change card     → /changes/:id     (technician, ops)
                                 └─ "Write it instead" → /jobs/:id/new (technician)

Start talking opens the conversation full screen (features/voice/voice-screen.tsx) over Home.
Signed out, there are two screens: /login (a work email, or "Continue as" for accounts used on this device)
and /create (create an organization; you become its admin).

            Team  /team  (admin, supervisor): the organization's People · Clients · Jobs · Prices
              ├─ Add a person   → /team/people/new, edit → /team/people/:userId   (admin)
              ├─ Add a client   → /team/clients/new                               (admin, supervisor)
              └─ Book a job     → /team/jobs/new                                  (admin, supervisor)
            An admin's Home also shows "Set up <organization>", a six-step checklist that
            links to those screens and disappears once every step is done. Its "Fill it in
            for me" button adds a sample team, client and job in one tap; then "Try it as
            your team" lists them, each with a Sign in button.
```

| Folder                   | What is in it                                                            |
| ------------------------ | ------------------------------------------------------------------------ |
| `app.tsx`                | Signed-out vs signed-in, and the router built from `routes.tsx`          |
| `routes.tsx`             | The route table: path → screen, which roles may open it, which are tabs  |
| `screens/`               | One file per route. A screen composes widgets; it holds no fetch code    |
| `features/<area>/api.ts` | Server state: TanStack Query hooks over the typed client                 |
| `features/<area>/*.tsx`  | Widgets for that area (voice screen, change card, job list, ops pulse …) |
| `components/`            | Shared UI with no data access (buttons, pills, money, the app shell)     |
| `auth/`                  | Session token, the current user, accounts known on this device           |
| `lib/`                   | Pure helpers: money and date formatting, labels                          |
| `api/`                   | The generated OpenAPI types and the HTTP client                          |

Who sees which tasks on Home (decided by the roles on the signed-in account):

| Person                               | Task cards                                                                |
| ------------------------------------ | ------------------------------------------------------------------------- |
| Yogesh · Worker                      | Their jobs (Accord talks about the one picked) and the open changes on it |
| Sunrise Hotel · Client               | Sign-offs waiting for them                                                |
| Ibrahim · Approver (also the expert) | Sign-offs and expert questions waiting for them                           |
| Somureddy · Admin                    | What needs attention across the business; workspace reset in Systems      |
| A new organization's admin           | The setup checklist until the team, a client and a job exist              |

**Deciding by voice.** Say "approve it" (or "accept it", "reject it"). Accord calls `propose_decision`, which
records nothing; the app shows a "Yes, approve" popup (`features/voice/decision-sheet.tsx`). Only the person's tap
calls the normal decision endpoint, so the approval limit, the binding to the exact version and the audit all apply.

**Talking over Accord.** Typing or speaking while Accord answers cuts it off: the browser drops its
queued audio (`BargeInDetector` in `features/voice/audio.ts` hears speech over playback) and the API
drops the rest of the old reply, so Accord answers the newest words.

**Look and motion.** Plain and calm: white cards (`card`) and sheets (`surface-raised`) on a warm grey
canvas, the system font, one teal accent; colour only for meaning (amber waiting, violet expert, rose
blocked). Screens slide in and sheets rise; reduced-motion settings turn it off.

Workspace reset is offered only in the demo company; a new organization keeps its own data.
To give every account work waiting, sign in as Somureddy (admin) and use **Live business systems → Reset workspace →
Reset with starter tasks** (`POST /api/v1/admin/test-reset?demo_tasks=true`).
