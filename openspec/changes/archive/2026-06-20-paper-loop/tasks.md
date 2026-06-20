## 1. Backend — models & store

- [x] 1.1 Define core types in `models.py` (`Signal` **with `expected_edge_usd`**, `MarketSnapshot`, `VerifiedQuote`, `Fill`, `Balances`, `EvaluationConfig`, `Watchlist`/`WatchlistEntry`, `Metrics`, `EquitySnapshot`, `Trade`, `JournalEntry`, `RiskBlock`, `CapitalSource`)
- [x] 1.2 `store.py`: aiosqlite schema + DAOs for agents, trades, equity_snapshots, journal, risk_blocks, evaluation_state, config_versions — every table carries `agent_id`; `trades` and `equity_snapshots` also carry `config_version_id` for per-version outcome attribution (the `lifecycle_events` log is deferred to Change #2b — no promote/demote/kill events in a PAPER-only slice)
- [x] 1.3 Startup migration + seed exactly one agent with Balanced EvaluationConfig (`market_mode=spot`, `promotion_mode=manual`), a `starting_balance` resolved from the `CapitalSource` seam (Spine/tests use a deterministic fixture; 2b wires real wallet read), and a default `watchlist` = top-N (default 4) of the liquidity ranking (fee tier resolved per token; deterministic fixture offline — no hardcoded symbols) on the versioned config row
- [x] 1.4 acceptance: `test_store_roundtrip` green (trade + snapshot + journal persist and read back)
- [x] 1.5 acceptance: `test_seed_creates_root_config_version` + `test_config_versions_outcome_attribution` green

## 2. Backend — market, quotes, portfolio

- [x] 2.1 `quotes.py`: `QuoteVerifier` protocol + `VerifiedQuote`; divergence (`max_quote_divergence_bps`) and stale (`max_block_age_s`) guards raising `QuoteDivergence`/`QuoteStale`/`InsufficientLiquidity`
- [x] 2.2 `market.py`: deterministic seeded `ReplayFeed` implementing the verifier over the active `watchlist` (price series, fee tiers, gas_usd, block age per symbol); the loop evaluates every watchlist asset each tick
- [x] 2.3 `portfolio.py`: mark-to-market spot portfolio; equity marks to current verified price each cycle
- [x] 2.4 `liquidity.py`: `LiquiditySource` protocol — ranks eligible-149 by PancakeSwap pool liquidity → top ~7 candidates (fee tier per token); default selection = top-N (default 4), user picks any 3–5 (no hardcoded symbols/tiers); interface-backed with a deterministic fixture; runs off the money path; falls back to cached ranking, else the fixture, when the live source is down
- [x] 2.5 acceptance: `test_portfolio_marks_to_price` + `test_quote_guards` + `test_seeded_watchlist_and_loop_scope` + `test_liquidity_ranking_and_default_selection` + `test_ranking_off_money_path` + `test_source_unavailable_falls_back` green

## 3. Backend — signals, fees, execution

- [x] 3.1 `signals.py`: `SignalEngine` protocol (`generate`, `should_exit`) + `RandomSignalEngine` (spot: BUY/SELL/HOLD/STAND_ASIDE only, never SHORT; emits a **seeded deterministic `expected_edge_usd`** so the fee filter has a real input)
- [x] 3.2 `fees.py`: fee filter — `check()` (`signal.expected_edge_usd > min_edge_cost_multiple × total_cost` from `VerifiedQuote`); the cheap `pre_check()` pre-stage is deferred to Change #2b (a live-mode optimization — quotes are free off the replay feed)
- [x] 3.3 `execution.py`: `Executor` protocol + `PaperExecutor` pessimistic fill (`fill_price`, `fill_cost` per API & DSL §1, on the verified quote — TWAK-sourced in prod, replay in tests); reject SHORT on spot
- [x] 3.4 acceptance: `test_paper_fill_pessimistic` + `test_fee_filter_rejects_small_edge` + `test_stub_never_shorts_spot` green

## 4. Backend — risk engine

- [x] 4.1 `risk.py`: `RiskEngine` pre-trade `evaluate()` returning `VetoResult`; rules from EvaluationConfig (daily DD, max DD, consecutive-loss stand-aside)
- [x] 4.2 Emit `risk_veto`: write `risk/blocks` row (`layer: policy`), journal entry naming the rule, publish WS event; map to `RISK_VETO` on user actions
- [x] 4.3 Paper-breach handling: log + journal + mark config run failed; keep paper-trading (no status change)
- [x] 4.4 Eligibility signal: ELIGIBLE iff positive expectancy after fees + `trade_floor` met + no max-DD breach; else "Evaluating", extend window if floor unmet
- [x] 4.5 acceptance: `test_risk_veto_emitted` + `test_consecutive_loss_standaside` + `test_eligibility_window_extends` green

## 5. Backend — paper loop

- [x] 5.1 `journal.py`: deterministic-template journal writer (LLM optional, off money path)
- [x] 5.2 `events.py`: in-process WS pub/sub hub
- [x] 5.3 `loop.py`: asyncio scheduler with a single-tick entrypoint — pull (every watchlist asset) → signal → verify → `check` → risk → execute/skip → snapshot → journal; skip-and-journal on quote failure (no mid fallback); **hard limits: `max_concurrent = 1`; while flat, pick the passing asset with the highest `expected_edge_usd` (deterministic tiebreak by symbol)**
- [x] 5.4 acceptance: `test_one_cycle_completes` + `test_cycle_skip_and_journal_on_quote_fail` + `test_loop_picks_highest_edge_asset_under_single_position` + `test_buy_sizes_in_usd_notional_not_token_count` green

## 6. API & WebSocket (＋ contract freeze)

- [x] 6.1 `api.py`: REST routers — `GET /agents/current` (canonical; single seeded agent), `…/equity` (support `?from&to&interval`; server-side downsample with `equity=last in bucket`, `dd_from_peak=worst (most-negative) in bucket`, sparse buckets), `…/trades`, `…/journal`, `…/evaluation` (includes canonical `metrics`; in-sample/OOS/regime split are `null` in PAPER), `…/risk/objectives`, `…/risk/blocks`, `GET …/watchlist/candidates` (ranked candidates + count-based presets Top 3/4/5), `PUT …/watchlist` (commit selection as new versioned config), `GET …/config/versions`
- [x] 6.2 `ws.py`: `/ws/agents/current` pushing `snapshot`, `trade`, `journal_entry`, `risk_veto`, `status_change` (PAPER ↔ ELIGIBLE/Evaluating); localhost open without token
- [x] 6.3 Wire loop + WS hub into `main.py` startup; **export OpenAPI; regenerate `packages/api-types` — this is the contract freeze that unblocks the `dashboard` change**
- [x] 6.4 acceptance: `test_api_equity_trades_journal` + `test_ws_pushes_snapshot_and_risk_veto` + `test_ws_endpoint_delivers_journal_entry_frame` + `test_watchlist_candidates_and_commit` + `test_equity_interval_downsamples_preserving_worst_dd` + `test_config_versions_read` green

## 7. Integration & commit (backend)

- [ ] 7.1 End-to-end: `just api-dev` boots the API; agent paper-trades headless; API serves `equity`/`trades`/`journal`; WS pushes `snapshot`/`risk_veto` (verify with a WS client, no UI needed)
- [ ] 7.2 Manual check: tighten a rule → real `risk_veto` appears in journal + risk blocks + over WS
- [ ] 7.3 `openspec validate paper-loop --strict` passes; `uv run pytest -q` green; `packages/api-types` regenerated and committed
- [ ] 7.4 First git commit on a branch (`paper-loop` acceptance green)
- [x] 7.5 acceptance: full backend `pytest` suite green

## 8. Code-review corrections (documented)

- [x] 8.1 `design.md` — Implementation corrections section (Decisions 8–14) + Decision 4 WS note fixed
- [x] 8.2 Delta specs updated (`execution`, `agent-core`, `risk-engine`) with scenarios for review fixes
- [x] 8.3 `docs/API & DSL Reference.md` — executor order shape (`notional_usd` vs token `size`) clarified
- [x] 8.4 `openspec validate paper-loop --strict` green (run after §8 doc edits)
