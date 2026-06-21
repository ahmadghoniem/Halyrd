# AGENTS.md — working agreement for AI agents on Halyrd

Project-level context for any AI coding agent (Kimi Code CLI, Claude Code, Cursor, …). Read this first, then the canonical docs it points to. **Do not duplicate doc content — link to it.**

## What Halyrd is
Self-custodial AI trading agent: paper-trades live crypto under a strict risk policy, proves discipline on a real track record, then graduates to live trading on BSC. BNB Hack entry — Track 1 (live agent, Jun 22–28) + Track 2 (CMC Strategy Skill, `skill/`, due Jun 21).

## Repo map
- `apps/api` — Python · FastAPI + asyncio + SQLite agent (uv). The backend / money path.
- `apps/dashboard` — TanStack Start dashboard (the product UI).
- `apps/www`, `apps/docs` — Astro marketing + docs sites (stubs; do not work on unless asked).
- `packages/api-types` — TS types generated from the backend OpenAPI (the FE↔BE contract).
- `packages/ui` — shared design tokens (all apps) + React components (dashboard only).
- `openspec/` — specs + change proposals. `docs/` — canonical design docs.

## Toolchains (polyglot)
- JS/TS graph: **Turborepo + pnpm**. Python backend: **uv**. Cross-language entry: **`justfile`**.
- Common commands: `just dev` (api + dashboard), `just api-dev`, `just dashboard-dev`, `just test`.
- Backend tests: `cd apps/api && uv run pytest -q`.

## How work is structured — OpenSpec (read this carefully)
Work is planned as **one change per vertical slice**. OpenSpec is a **CLI** (`openspec …`), not an MCP.

- `openspec/specs/` = the agreed **contract** (the "what is true"). The `api` and `metrics` specs here are a **contract reference**, NOT a build list.
- `openspec/changes/<name>/` = a proposed change: `proposal.md`, `design.md`, `tasks.md`, and delta `specs/`.
- Useful commands: `openspec list`, `openspec view`, `openspec validate <change> --strict`.

**When implementing a change:**
1. **Build strictly from that change's `tasks.md`** — not from the full `api` spec, not from the design docs' future/roadmap sections.
2. Work **group by group**; after each group run the named acceptance tests. **A task is done only when its named test passes.** Tick `- [ ]` → `- [x]`.
3. Commit after each green group.
4. Never build anything in the change's "Out of scope" section or in `docs/ROADMAP.md` (those are future changes — see ROADMAP for what's deferred and to which change).
5. If a spec is ambiguous, **stop and ask** — do not invent scope.

## Conventions
- **No root `.env`** — each app owns `apps/<app>/.env`. Secrets never committed.
- Import across packages by name (`@repo/ui`), never relative paths into another package.
- Single-agent schema: an `agents` singleton row holds identity/status; the dependent tables (trades, equity_snapshots, journal, risk_blocks, evaluation_state, config_versions) carry no `agent_id`. Resources are addressed at flat root paths (`/agent`, `/trades`, …), not under an `/agents/{id}` prefix. Multi-agent fleet is parked post-hackathon (D10).
- Line endings: LF (`.gitattributes` enforces it).
- No marketing phrasing in docs/specs; keep it factual.

## Current work: `paper-loop` (backend spine)
Headless paper agent → FastAPI/WS → a real `risk_veto`. Briefing: `docs/artifacts/paper-loop-spec-review.html`. **Invariants that must not be violated:**
- Never fill at mid — fills come from the verified quote (TWAK `--quote-only`; replay feed in this slice) + pessimistic slippage + real fee + gas.
- LLM off the money path — journal prose only; a trade must proceed if the LLM is down.
- Quote failure → skip + journal; never fall back to mid.
- Liquidity ranking runs only at spawn/on-demand, never per cycle; fixture-backed.
- Spot never SHORTs. Protocol-first seams (`QuoteVerifier`/`Executor`/`SignalEngine`/`LiquiditySource`).
- Deterministic + offline: replay feed is seeded; the loop has a single-tick entrypoint.
- PAPER-only — no live/promotion/demotion transitions, no `LiveExecutor`, no `pre_check`, no `lifecycle_events` (all deferred to Change #2b — see `docs/ROADMAP.md`).

## Canonical docs (source of truth)
- `docs/Halyrd — Architecture.md` — components + decisions (D1–D22) + build order.
- `docs/API & DSL Reference.md` — quote/fill model, data model, API surface (🔵 build-now / 🟡 roadmap).
- `docs/Halyrd — Frontend.md` — screens/flows/UX.
- `docs/ROADMAP.md` — everything intentionally deferred, by future change.
- `skills/monorepo-conventions/SKILL.md` — monorepo rules in detail.
