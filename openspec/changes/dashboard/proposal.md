## Why

The `paper-loop` change stands up the backend agent and **freezes the OpenAPI contract** (`packages/api-types`). This change (`dashboard`) ships the **visible half of the spine**: the `/` dashboard that consumes that contract and proves the policy layer is observable — equity curve, journal, KPI strip, and a live `risk_veto`.

It runs **in parallel** with `paper-loop` (D21: don't serialize backend-then-frontend). Once the contract is frozen, the frontend is built against the generated `api-types` + a **mock WS feed / fixtures** — so UI/UX can be iterated freely without touching the backend. The two changes synchronize on the contract, not on each other's completion.

## What Changes

- **Migrate `apps/dashboard` Vite → TanStack Start** (locked D17 target): `src/routes/__root.tsx`, `index.tsx` (`/`); Tailwind + `@repo/ui` dark tokens.
- **Zustand stores + one WS client.** `useAgentStore` (status/phase/equity/heartbeat), `useJournalStore`, `useUiStore` (WS connection state) — the three the dashboard needs; a single WS client hydrates them. `useRiskStore`/`useTradesStore`/`useConfigStore` stubbed for later.
- **`/` dashboard (agent zone only):** Recharts equity curve (phase shading + live `snapshot` append), journal feed (tag chips, live `journal_entry`), KPI strip (canonical `Metrics`, six fields), **PAPER** status badge ("Forward testing").
- **Watchlist picker panel** (in-zone, no separate route): reads `…/watchlist/candidates`, shows ranked candidates + recommended presets, lets the user pick 3–5 or a preset, commits via `PUT …/watchlist`. The dashboard renders on the seeded preset default, so the picker is an override, not a gate.

## Capabilities

### New Capabilities
- `dashboard`: TanStack Start app, `/` equity curve + journal + KPI strip + PAPER badge, watchlist picker panel (ranked candidates + recommended presets, in-zone — no separate route), WS live update, dark theme, agent-zone-only (research/fleet deferred).

### Modified Capabilities
- None — this change consumes the `api` and `metrics` contracts produced by `paper-loop`; it does not change them. A discovered contract gap is a follow-up change against `paper-loop`'s specs.

## Impact

- **Code:** `apps/dashboard/` migrated to TanStack Start (`src/routes/`, Zustand stores, Recharts, watchlist picker panel). Consumes `packages/api-types` (frozen by `paper-loop` task 6.3).
- **Deps:** `@tanstack/react-start`, `zustand`, `recharts`, `tailwindcss` (already present), `vitest` for component tests.
- **Depends on:** `paper-loop` task 6.3 (OpenAPI → `api-types`). Can start against the generated types + a mock WS feed before `paper-loop` is fully green.
- **Out of scope:** `/research` `/agents` `/risk` `/config` `/identity` `/settings` screens (Change #3); live-week event UI — `twak_block`/`promotion`/`demotion`/kill-switch surfaces (Change #2b); futures (D20).
