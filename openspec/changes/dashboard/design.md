## Context

The visible half of Change #1 (Architecture §7), split from `paper-loop` at the OpenAPI contract so it can be built in parallel (D21). `apps/dashboard` is currently a Vite+React scaffold; this change migrates it to TanStack Start (D17) and ships the `/` agent zone. It consumes `packages/api-types` (frozen by `paper-loop`) and a mock WS feed during development, then points at the real API for integration. Source of truth for UX is the docs (Frontend §2–4/§6/§10); this doc says how, not what.

## Goals / Non-Goals

**Goals:**
- TanStack Start `apps/dashboard` rendering `/` (agent zone): equity curve + journal + KPI strip + PAPER badge, live over WS.
- Three Zustand stores hydrated by a single WS client; clean separation of connection state.
- Watchlist picker panel consuming `…/watchlist/candidates` and committing via `PUT …/watchlist`.
- Buildable against the frozen `api-types` + a mock WS feed, so UI/UX iterates without backend changes.

**Non-Goals:**
- Any backend logic — owned by `paper-loop`.
- Other routes/zones (`/research /agents /risk /config /identity /settings`) and their stores (Change #3).
- Live-week event surfaces: `twak_block`, `promotion`, `demotion`, kill switch (Change #2b).
- Futures (D20).

## Decisions

**1. TanStack Start migration (chosen).** Replace the Vite scaffold with TanStack Start under `apps/dashboard/src/routes/` (`__root.tsx`, `index.tsx` = `/`). Dark Rewynd theme tokens from `@repo/ui` (Frontend §10). *Alternative:* keep Vite — rejected (D17 locks TanStack Start; avoid reworking later).

**2. Stores (Zustand, Frontend §6).** `useAgentStore` (status/phase/equity/heartbeat), `useJournalStore`, `useUiStore` (WS connection state) — the three this slice needs. `useRiskStore`/`useTradesStore`/`useConfigStore` are stubbed for later. One WS client subscribes to `/ws/agents/{id}` and hydrates the stores; REST seeds initial state on load.

**3. Build against a mock WS feed first.** A fixture-backed mock WS feed (emitting `snapshot`/`trade`/`journal_entry`/`risk_veto`/`status_change` per the frozen `api-types`) lets the dashboard be developed and tested before/independently of a running backend. Integration (task 4) swaps in the real `/ws/agents/{id}`.

**4. Watchlist picker is an in-zone panel, not a route.** Keeps routing minimal: a panel/modal on `/` reads `…/watchlist/candidates`, shows ranked candidates + recommended presets, lets the user pick 3–5 or a preset, and `PUT`s the selection. Because the agent boots on a seeded preset default, the dashboard renders without forcing the picker first.

## Risks / Trade-offs

- **Contract drift between mock feed and real API** → the mock feed is generated from the frozen `api-types`, not hand-written shapes; integration (task 4) is the check. A discovered gap is a follow-up change against `paper-loop`, not silent local patching.
- **Scope creep into other zones** → strictly `/` agent zone, three stores, one WS client; everything else deferred to Change #3.
- **TanStack Start migration churn** → keep the migration mechanical (routes + root shell) and layer dashboard components on top; don't redesign tooling.

## Open Questions

- None blocking. Depends on `paper-loop` task 6.3 (OpenAPI → `api-types`) being available to generate types against; until then, develop against a hand-seeded copy of the generated types and reconcile at integration.
