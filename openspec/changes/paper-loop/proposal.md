## Why

Halyrd needs the **policy layer proven end to end** before any live/identity/strategy work (Architecture §7 Change #1, D21). This change (`paper-loop`) builds the **backend half** of that spine: a headless paper agent → API → a real `risk_veto`, provable entirely via pytest + the API with **no UI**. It de-risks the buildable parts first (D19) and gives every later slice a working skeleton.

Its sibling change (`dashboard`) ships the visible half and **consumes the frozen OpenAPI contract** this change exports (`packages/api-types`). Splitting at the contract is what lets backend and frontend proceed **in parallel** (D21: don't serialize backend-then-frontend) — the contract freeze (task 6.3) is the synchronization point, not archiving.

## What Changes

- **Headless paper agent.** SQLite `store`, a **price-aware** virtual portfolio, a pluggable `SignalEngine` with a `RandomSignalEngine` **stub** (D19), and an asyncio scheduler loop (`pull → signal → fee filter → risk → execute/skip → snapshot → journal`, Architecture §3.7) that runs PAPER-only, headless.
- **Versioned watchlist + PancakeSwap-ranked candidates.** The agent's `watchlist` is part of its **versioned config** (Architecture §3.1, §4.1), not a hardcoded constant — so forward-test and live trade the identical set and the universe is user-owned. A backend `LiquiditySource` ranks the eligible-149 by **PancakeSwap pool liquidity**, surfaces the top ~7 candidates (fee tier resolved per token), and lets the user pick **any 3–5** (seeded default = **top-N, default 4**) — no hardcoded symbol lists or named tiers, every selection derived from the ranking. The API exposes these (the dashboard renders the picker). Ranking runs **off the loop's money path** (spawn/on-demand only) and behind an interface with a **deterministic fixture** for tests; the agent is always **seeded with the top-N (default 4) of the ranking** (live → cached → bundled fixture), so headless/offline boot never blocks. This liquidity *ranking* for universe selection is distinct from the fill-*quote* path; the TWAK allowlist ⊇ watchlist re-sync (§3.5) lands with live execution (Change #2b).
- **Honest paper execution.** `Executor` protocol with a `PaperExecutor` using the **pessimistic fill model** (verified quote × slippage + real fee tier + gas, never CMC mid — API & DSL §1). The verified quote source is **TWAK `--quote-only`** (the same source paper and live will both price off — API & DSL §1); in this slice it is fed by a **deterministic replay feed** behind the `QuoteVerifier` interface so the loop is offline and testable. Real TWAK wiring is deferred to Change #2b behind the same interface.
- **Risk Engine policy layer (paper subset).** Fee filter (single-stage in this slice; the cheap `pre_check()` pre-stage is a 2b live-mode optimization), pre-trade veto emitting the **`risk_veto`** domain event (`RISK_VETO`), paper-breach logging that keeps trading, consecutive-loss stand-aside, EvaluationConfig **Balanced** default on spawn, and an "Evaluating/ELIGIBLE" signal (Architecture §3.3–3.4, §4).
- **Minimal FastAPI + WebSocket.** Implements the Spine subset of the locked `api` contract: `GET …/equity|trades|journal|evaluation|risk/objectives|risk/blocks`, `GET …/watchlist/candidates`, `PUT …/watchlist`, `GET /agents/current`, and `WS /ws/agents/{id}` pushing `snapshot`, `trade`, `journal_entry`, `risk_veto`, `status_change`. **OpenAPI exported for `packages/api-types` codegen (D17) — the contract freeze that unblocks the `dashboard` change.**
- **First git commit** when `paper-loop` acceptance tests are green.

## Capabilities

### New Capabilities
- `agent-core`: SQLite store, price-aware portfolio, `SignalEngine` protocol + `RandomSignalEngine` stub, asyncio paper loop/scheduler, versioned watchlist + `LiquiditySource` PancakeSwap ranking (off money path, fixture-backed), LLM-off-the-money-path invariant.
- `risk-engine`: fee filter (`check` on the verified quote; `pre_check` pre-stage deferred to 2b), pre-trade `risk_veto`, paper-breach logging, consecutive-loss stand-aside, EvaluationConfig Balanced default, eligibility signal (paper subset).
- `execution`: `Executor` protocol, `PaperExecutor` pessimistic fill model, `QuoteVerifier` interface (TWAK `--quote-only` as the real source; replay-backed in this slice), skip-and-journal on quote failure, spot-only `SHORT` rejection.

### Modified Capabilities
- `api`: no requirement change — this change implements a subset of the existing locked contract seed; endpoints/events not built this slice remain specified for later changes.
- `metrics`: no requirement change — the API computes/serves the canonical `Metrics` contract seed (the `dashboard` change is its first UI consumer).

## Impact

- **Code:** `apps/api/src/halyrd_api/` (new modules: `store`, `portfolio`, `market` replay feed, `signals`, `fees`, `risk`, `execution`, `quotes`, `liquidity` (PancakeSwap ranker), `loop`, `events`, `api`, `ws`, `journal`, `models`); `packages/api-types` regenerated from OpenAPI (the contract handoff to `dashboard`). **No frontend in this change.**
- **Deps:** backend already has fastapi/uvicorn/aiosqlite/pydantic; add `pytest-asyncio` usage.
- **Out of scope (this change):** all frontend (→ `dashboard` change); live execution / TWAK / `twak_block` / kill switch (2b), real TWAK quote wiring (2b), ERC-8004 identity (2a), promotion/demotion/live-lockout transitions (2b — this change is PAPER-only), TWAK allowlist ⊇ watchlist sync (2b), DSL compiler / backtest builder / `BacktestSession` (deferred), futures (D20).
