## Context

Fresh repo, no code seed (D18). Existing scaffold: Turborepo + pnpm + uv; `apps/api` is a FastAPI stub (`halyrd_api.main`, health + `/agents/current` stub, one passing test); `apps/dashboard` is a Vite+React scaffold (migrated to TanStack Start by the **sibling `dashboard` change**, not here); `packages/{api-types,ui,typescript-config,eslint-config}` wired. This is the **backend half of Change #1** (Architecture §7) — the first vertical slice, split at the OpenAPI contract so frontend can proceed in parallel. It must run headless and offline so acceptance is deterministic; live RPC, TWAK, identity, and the DSL pipeline are later slices. Source of truth is the docs (Architecture, API & DSL §1/§3/§4); this doc says how, not what.

## Goals / Non-Goals

**Goals:**
- Headless PAPER loop persisting to SQLite, proving the policy layer end to end (a real `risk_veto`).
- Honest paper fills (pessimistic model on a verified quote) with all cost logic real.
- Minimal API + WS serving the Spine subset of the `api` contract; **OpenAPI → `api-types` (the contract freeze that unblocks the `dashboard` change).**

**Non-Goals:**
- All frontend (TanStack Start migration, dashboard, stores, watchlist picker UI) → the **sibling `dashboard` change**. This change only serves the API the dashboard consumes.
- LiveExecutor / TWAK / `twak_block` / kill switch / x402 (Change #2b).
- Real TWAK `--quote-only` wiring (Change #2b) — this change uses a replay feed behind the same `QuoteVerifier` interface.
- ERC-8004 identity (Change #2a); promotion/demotion/live-lockout state transitions (2b — this change is PAPER-only).
- DSL compiler, backtest builder, `BacktestSession` (deferred).
- Futures (D20).

## Decisions

**1. Module layout under `apps/api/src/halyrd_api/`.** New modules: `models.py` (pydantic + dataclasses: `Signal`, `MarketSnapshot`, `VerifiedQuote`, `Fill`, `Balances`, `EvaluationConfig`, `Watchlist`/`WatchlistEntry`, `Metrics`, `EquitySnapshot`, `Trade`, `JournalEntry`, `RiskBlock`), `store.py` (aiosqlite schema + DAOs, `agent_id` on every table), `portfolio.py` (mark-to-market spot portfolio), `market.py` (`ReplayFeed` — seeded deterministic price/quote source implementing the `QuoteVerifier` interface), `quotes.py` (`QuoteVerifier` protocol + `VerifiedQuote`, divergence/stale checks), `signals.py` (`SignalEngine` protocol + `RandomSignalEngine`), `liquidity.py` (`LiquiditySource` protocol — PancakeSwap pool-liquidity ranker → top-~7 candidates; user picks any 3–5, default top-N; fixture-backed in tests, off the money path), `fees.py` (fee filter — `check`; cheap `pre_check` pre-stage deferred to 2b), `risk.py` (`RiskEngine`, `EvaluationConfig`, eligibility, `VetoResult`), `execution.py` (`Executor` protocol + `PaperExecutor` fill model), `journal.py` (entry writer; LLM optional, off money path), `loop.py` (asyncio scheduler — pull→signal→verify→check→risk→execute/skip→snapshot→journal), `events.py` (WS hub/pub-sub), `api.py` (REST routers), `ws.py` (`/ws/agents/{id}`), `main.py` (app wiring + startup seeds one agent + starts loop). Keep modules thin and protocol-first so 2b swaps `ReplayFeed`→real TWAK `--quote-only` source and `PaperExecutor`→`LiveExecutor` with no brain changes.

**2. Replay feed over real data (chosen).** The Spine runs on a seeded `ReplayFeed` (deterministic price series + fee tiers + gas + block age) so the loop is offline and tests are reproducible (named tests green). Real cost logic — fee filter, pessimistic slippage/fee/gas fill, divergence/stale guards — is real and fed mock `VerifiedQuote`s. *Alternative considered:* wire live CMC + TWAK quotes now — rejected: injects network flakiness and non-determinism into the first slice for no acceptance benefit. The `QuoteVerifier` interface is the seam; 2b drops in the real TWAK `--quote-only` implementation.

**3. PaperExecutor vs LiveExecutor wiring.** Only `PaperExecutor` exists this slice; it is the single Executor wired into `loop.py`. `LiveExecutor` is **not built** — promotion that swaps it in is Change #2b. The agent is PAPER-only, so no LIVE/DEMOTED transitions occur; the Risk Engine runs its paper-breach (log-and-continue) path only.

**4. API + WS = Spine subset of the locked `api` contract.** REST: `GET /agents`, `GET /agents/{id}` + `/agents/current` alias, `GET …/equity|trades|journal|evaluation|risk/objectives|risk/blocks`, plus `GET …/watchlist/candidates` (ranked candidates + recommended presets for the picker) and `PUT …/watchlist` (commit the user's selection as a new versioned config). WS `/ws/agents/{id}` pushes `snapshot`, `trade`, `journal_entry`, `risk_veto`, `status_change` only (no `twak_block`/`promotion`/`demotion` — those need 2b). Quote skips (`quote_skip` journal type) are journaled **and** pushed as `journal_entry` over WS. Localhost WS is open without a token (single-user local dev). FastAPI exports OpenAPI → `pnpm`/codegen regenerates `packages/api-types`.

**5. Frontend is a separate change.** All UI (TanStack Start migration, `/` dashboard, Zustand stores, the watchlist picker panel) lives in the sibling `dashboard` change, built in parallel against this change's frozen `api-types` + a mock WS feed. This change's responsibility stops at the API/WS contract and the `…/watchlist/candidates` + `PUT …/watchlist` endpoints the picker will consume.

**6. Determinism for the `risk_veto` acceptance.** A test seeds a tight `daily_drawdown_pct` and a replay series that drives a proposed order to breach it, asserting: veto returned, `risk/blocks` row (`layer: policy`), `risk_veto` WS event, journal entry naming the rule. This is the headline acceptance for the slice.

**7. Watchlist: PancakeSwap-ranked, user-picked at spawn, off the money path (chosen).** The agent's tradeable universe is an explicit `watchlist` on the **versioned config row** (alongside `EvaluationConfig`), user-owned and identical for forward-test and live (Architecture §3.1, §4.1). A `LiquiditySource` collaborator ranks the eligible-149 by **PancakeSwap pool liquidity** and returns the top ~7 candidates (each with a resolved fee tier). The user picks **any 3–5**; the seeded default is the **top-N (default 4)** — no hardcoded symbol list or named tiers, every selection derived from the ranking. `GET …/watchlist/candidates` serves them; the dashboard picker writes the choice via `PUT …/watchlist` as a new versioned config. *Critically, ranking is off the loop's money path:* it runs only at spawn/on-demand, never per-cycle, so the loop stays offline-deterministic. `LiquiditySource` is interface-backed — a **deterministic fixture** in tests, the real PancakeSwap pool query in the running app — and the agent is always **seeded with the top-N (default 4) of the ranking** — from the live source, else the most recent cached ranking, else a bundled deterministic fixture (no hardcoded symbol list) — so headless boot and tests never depend on a live call and the picker is an override, not a gate. This liquidity *ranking* for universe selection is deliberately distinct from the TWAK fill-*quote* path (the real source in 2b, Decision 2): different concern, different seam, off the money path. `models.py` carries `Watchlist`/`WatchlistEntry`; `store.py` persists it; `liquidity.py` is the ranker; `market.py` (replay feed) + `portfolio.py` iterate the active set. *Deferred (2b):* the TWAK allowlist ⊇ watchlist re-sync (§3.5) — no TWAK layer exists to sync against in the Spine.

## Implementation corrections (post code-review)

Corrections discovered during implementation review. Rationale lives here (not scattered code comments); behavioral contracts are in the delta specs.

**8. Buy order sizing — USD notional vs token quantity (chosen).** *Problem:* the loop passed `equity × 0.9` (USD budget) through as `Fill.size`, but the portfolio treats `Fill.size` as base-token quantity — spending `size × fill_price` cash and holding `size` tokens. On a $10k book this drove cash negative and ~2× leveraged spot. *Fix:* buys accept `notional_usd` (quote-asset deployed); `Fill.size` is always base-token qty received (`notional / fill_price`); portfolio positions remain token-denominated. *Why:* aligns fee filter (USD notional), quote verifier (`amount_in` in USD on buy), and portfolio accounting. Acceptance: `test_buy_sizes_in_usd_notional_not_token_count`, `test_paper_fill_pessimistic`.

**9. Single verified quote per decision (chosen).** *Problem:* fee filter and executor each called `verify()` independently — harmless on replay, but in 2b/live that's two RPC round-trips and the fill can price off a different quote than the filter approved. *Fix:* pass the already-verified `VerifiedQuote` into `execute()`. *Why:* one quote per trade decision is required for honest paper/live parity.

**10. Journal WebSocket push (chosen).** *Problem:* `ws.py` subscribed to `journal_entry` but the loop never published it — journal lines were SQLite-only. *Fix:* centralize via `loop._journal()` — every persist also publishes `{ts, type, tags[], body}`. *Why:* dashboard journal feed depends on live `journal_entry` events (API & DSL §WS).

**11. Daily drawdown window (chosen).** *Problem:* `daily_peak_equity` was set once at startup and only ratcheted up — daily DD enforcement measured drawdown from the all-time peak, not the day's peak. *Fix:* reset `daily_peak_equity` on UTC day rollover; persist `last_reset_ts` in `evaluation_state`. Distinct from lifetime `peak_equity` in `portfolio.py` (used for max DD). *Why:* `daily_drawdown_pct` in EvaluationConfig is explicitly a daily rule.

**12. Active config reload on watchlist commit (chosen).** *Problem:* `PUT …/watchlist` wrote a new config version to SQLite but the running `PaperLoop` kept the startup watchlist, rules, and `config_version_id` — breaking per-version outcome attribution. *Fix:* `reload_active_config()` on commit; positions and cash carry over. *Why:* API edits must affect the live agent without restart; required for manual check 7.2 (tighten a rule → real veto).

**13. Stable journal pagination (chosen).** *Problem:* cursor was `ts` only; a single tick writes several journal rows with near-identical timestamps, so `ts < cursor` could drop or duplicate rows. *Fix:* composite cursor `ts|rowid`, order `(ts DESC, rowid DESC)`. *Why:* REST journal pagination must be stable under burst writes.

**14. Portfolio-level risk veto once per tick (chosen).** *Problem:* pre-trade veto ran inside the per-candidate loop — N BUY candidates produced N identical `risk_veto` rows and WS events in one tick. *Fix:* evaluate veto once before candidate scan. *Why:* veto is portfolio-level (drawdown, streak), not per-symbol.

## Risks / Trade-offs

- **Replay feed diverges from live behavior** → keep all cost/guard logic real and only mock the quote *source*; 2b validates against real TWAK `--quote-only` behind the same interface.
- **Contract gaps surface late (during frontend build)** → the `dashboard` change builds against the frozen `api-types`; if a missing field appears, it's a small follow-up change against the current spec, not a reason to hold this change open. Archive this change on its own (backend) acceptance.
- **Over-fragmented spec deltas** → kept to three backend capabilities (`agent-core`, `risk-engine`, `execution`) matching the build-order module groups; `api`/`metrics` stay as contract seeds, not re-delta'd; `dashboard` is its own change.
- **Async loop + test flakiness** → loop exposes a single-tick entrypoint so tests drive cycles synchronously instead of waiting on the scheduler.
- **PancakeSwap unreachable at spawn / ranking non-determinism** → `LiquiditySource` is interface-backed (deterministic fixture in tests) and ranking runs off the loop's money path; if the live pool query fails at spawn, fall back to the most recent cached ranking (else a bundled deterministic fixture) so agent creation never hard-blocks and the headless loop is unaffected.
- **Per-tick SQLite transaction not wrapped** → the store uses a single shared `aiosqlite` connection for both the background loop and REST handlers; a connection-level transaction would capture interleaved API writes. Deferred to Change #3 (dedicated loop connection or connection pool) — each insert commits independently for now; API readers may observe partial tick state.

## Open Questions

- None blocking. Previously open, now resolved: watchlist source → versioned config, PancakeSwap-ranked candidates, user-picked (any 3–5) at spawn over a top-N default (live → cached → fixture; no hardcoded symbols), ranking off the money path behind a fixture-backed interface (Decision 7); journal prose → deterministic template in the Spine, with Featherless a deferred opportunistic enhancement (LLM is off the money path either way, D6).
