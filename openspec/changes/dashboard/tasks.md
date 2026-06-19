## 1. Migrate apps/dashboard to TanStack Start

- [ ] 1.1 Migrate `apps/dashboard` Vite → TanStack Start (`src/routes/__root.tsx`, `index.tsx` = `/`); Tailwind + `@repo/ui` dark tokens
- [ ] 1.2 acceptance: app boots via `pnpm dev`, `/` renders the shell with dark theme

## 2. Stores + WS client

- [ ] 2.1 Zustand stores: `useAgentStore`, `useJournalStore`, `useUiStore` (connection state); stub `useRiskStore`/`useTradesStore`/`useConfigStore`
- [ ] 2.2 Single WS client subscribing `/ws/agents/{id}`, hydrating the stores; REST seeds initial state on load
- [ ] 2.3 Mock WS feed (from frozen `api-types`) emitting `snapshot`/`trade`/`journal_entry`/`risk_veto`/`status_change` for dev + tests
- [ ] 2.4 acceptance: `test_ws_client_hydrates_stores` green (mock feed events land in the right stores)

## 3. `/` dashboard (agent zone)

- [ ] 3.1 Recharts equity curve: phase shading + live `snapshot` append
- [ ] 3.2 Journal feed: tag chips + live `journal_entry`
- [ ] 3.3 KPI strip: canonical `Metrics` (six fields)
- [ ] 3.4 PAPER status badge ("Forward testing")
- [ ] 3.5 Watchlist picker panel (in-zone, no route): ranked candidates + recommended presets from `…/watchlist/candidates`, pick 3–5 or a preset, commit via `PUT …/watchlist`; renders on the seeded preset default without forcing it
- [ ] 3.6 acceptance: `equity-curve.test.tsx` + `kpi-strip.test.tsx` + `watchlist-picker.test.tsx` green (curve renders from fixture, KPI shows six fields, picker lists candidates + presets and commits a 3–5 selection)

## 4. Integration & commit (frontend)

- [ ] 4.1 Point the dashboard at the real `paper-loop` API: `just dev` boots api + dashboard; `/` renders the curve and updates on the real WS
- [ ] 4.2 Reconcile any mock-vs-real contract gap (file a follow-up change against `paper-loop` if a field is missing — do not patch shapes locally)
- [ ] 4.3 `openspec validate dashboard --strict` passes; `pnpm test` (vitest) green
- [ ] 4.4 acceptance: full frontend `vitest` suite green; end-to-end `/` live against the running agent
