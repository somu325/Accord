# apps/web — agent rules (in addition to the root AGENTS.md)

React 19 + TypeScript (strict) + Vite + pnpm. Layout: [docs/ARCHITECTURE.md §6](../../docs/ARCHITECTURE.md#6-appsweb).

## Commands
- `make check-web` before every PR (eslint, tsc, vitest, vite build).
- `make contracts` regenerates `src/api/schema.d.ts` — never edit that file by hand.
- E2E (`pnpm test:e2e`) needs the running stack; it runs in CI via `make e2e`. You can't run it in Codex — write it carefully
  and rely on the CI `stack` job.

## Rules
- All HTTP via the typed client in `src/api/client.ts`; all server state via TanStack Query hooks in `features/<x>/api.ts`.
- Money is `{amount_minor, currency}` end-to-end; format only with `formatMoney`. Never divide/multiply money in the UI.
- Never store anything except the session token in browser storage; never put tokens in URLs (except the one-time voice ticket).
- Mobile-first: test layouts at 390×844; touch targets ≥ 44 px.
- Accessibility: semantic elements, labels for inputs, visible focus, `aria-live` for voice/status updates.
- No `any`, no `// @ts-ignore`, no default exports except route components if the router requires.
- Show server envelope `error.message` and `error.next_action`; never show raw stack traces.
- Selectors for e2e: use `getByRole`/`getByLabel`; add `data-testid` only where no accessible name exists.
