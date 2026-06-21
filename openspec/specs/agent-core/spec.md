# Agent Core

## Purpose
Headless PAPER agent spine: asyncio scheduler loop, price-aware portfolio, SQLite persistence, versioned watchlist, and liquidity ranking off the money path. Built in Change #1 (`paper-loop`).
## Requirements
### Requirement: Paper scheduler loop
The system SHALL run an asyncio scheduler loop (cron-style, 15–30 min cadence, on-demand tick in tests) that for each cycle pulls market data, generates a signal, applies the fee filter and Risk Engine, executes or skips via the Executor, snapshots equity, and writes a journal entry (Architecture §3.7). The cycle SHALL complete without crashing even when no trade executes. Pre-trade risk veto MUST be evaluated once per tick (portfolio-level) before scanning entry candidates.

#### Scenario: One complete paper cycle
- **GIVEN** the agent is in PAPER mode with a seeded replay feed
- **WHEN** the scheduler fires one cycle
- **THEN** market data is pulled, `SignalEngine.generate()` is called, and fee + risk checks run in order
- **AND** the cycle completes and writes a journal entry even if the result is a skip

#### Scenario: Risk veto once per tick
- **GIVEN** multiple BUY candidates in one tick and a portfolio-level risk veto active
- **WHEN** the scheduler evaluates entries
- **THEN** the veto is evaluated once before candidate scanning
- **AND** only one `risk_veto` event is emitted for that tick

### Requirement: Pluggable SignalEngine stub
The backend MUST be built against the `SignalEngine` protocol (`generate`, `should_exit` per API & DSL §3) with a `RandomSignalEngine` stub so the build does not wait on a profitable strategy (D19).

#### Scenario: Stub satisfies protocol on spot
- **WHEN** `RandomSignalEngine.generate()` is called with a `MarketSnapshot` in spot mode
- **THEN** the returned signal is one of BUY, SELL, HOLD, or STAND_ASIDE
- **AND** SHORT is never emitted on spot

### Requirement: Price-aware portfolio
The system SHALL maintain a virtual spot portfolio whose equity is marked to the current verified price each cycle, so drawdown is computed from live-marked equity and never price-blind.

#### Scenario: Equity marks to price
- **WHEN** a position is open and the replay feed advances the price
- **THEN** the next equity snapshot reflects the mark-to-market change without a trade

### Requirement: SQLite persistence
The system SHALL persist the agent, trades, hourly equity snapshots, journal entries, risk blocks, evaluation state, and versioned configs in SQLite. The schema SHALL be single-agent: an `agents` table holding exactly one row (the seeded agent's identity/status, retained as the seam for Change #2a on-chain identity), and the dependent tables (`config_versions`, `evaluation_state`, `trades`, `equity_snapshots`, `journal`, `risk_blocks`) SHALL NOT carry an `agent_id` column or foreign key. `evaluation_state` SHALL hold exactly one row. The hackathon build SHALL seed exactly one agent. The previously documented `GET /agents` collection endpoint (never implemented) is removed from the contract; single-agent resolution is served by `GET /agent` (see the `api` spec).

#### Scenario: Trade roundtrip
- **WHEN** a completed paper trade is written to the store
- **THEN** `GET /trades` returns it with `phase=paper`

#### Scenario: Single-agent schema
- **WHEN** the migrated schema is inspected
- **THEN** the dependent tables have no `agent_id` column
- **AND** the `agents` table holds exactly one row

### Requirement: Versioned watchlist as tradeable universe
The agent's tradeable universe MUST be an explicit `watchlist` carried on the agent's versioned config (alongside `EvaluationConfig`), not a hardcoded constant, so forward-test and live trade the identical set (Architecture §3.1, §4.1). A new agent MUST be seeded with the **top-N of the liquidity ranking** (default N=4), each entry with a fee tier resolved per token at selection — **no hardcoded symbol list**. Committing a new selection MUST write a new versioned config. The loop, replay feed, and portfolio MUST trade only symbols in the active watchlist. The TWAK allowlist ⊇ watchlist sync is deferred to Change #2b.

#### Scenario: Seeded default watchlist
- **WHEN** an agent is seeded without a custom watchlist
- **THEN** its versioned config carries the top-N (default 4) of the liquidity ranking
- **AND** each entry has a fee tier resolved at selection

#### Scenario: Loop trades only the watchlist
- **WHEN** the scheduler runs a cycle
- **THEN** signals and fills are produced only for symbols in the active watchlist

### Requirement: Liquidity-ranked watchlist candidates
The system MUST rank the eligible token universe by **PancakeSwap pool liquidity** via a `LiquiditySource` collaborator and expose the top candidates (≈7), each with a resolved fee tier (Architecture §3.1, §4.1). The user selects **any 3–5** of the ranked candidates; the seeded default is the **top-N (default 4)**. There MUST be **no hardcoded preset symbol lists or named tiers** — every selection is derived from the ranking. Ranking MUST run only at spawn or on demand, never on the per-cycle money path, and MUST be interface-backed so tests use a deterministic fixture. If the live source is unavailable, the system MUST fall back to the most recent cached ranking, else a bundled deterministic ranking fixture, so agent creation never blocks.

#### Scenario: Ranked candidates
- **WHEN** watchlist candidates are requested for spawn
- **THEN** the top candidates are returned ranked by PancakeSwap liquidity, each with a fee tier
- **AND** the default selection is the top-N (default 4), with the user free to pick any 3–5

#### Scenario: Source unavailable falls back
- **WHEN** the live PancakeSwap liquidity source is unavailable at spawn
- **THEN** the most recent cached ranking (else a bundled deterministic fixture) is used and agent creation proceeds

#### Scenario: Ranking stays off the money path
- **WHEN** the scheduler runs a trading cycle
- **THEN** no PancakeSwap liquidity-ranking call is made during the cycle

### Requirement: LLM off the money path
The LLM MUST NOT touch the money path; it MAY write journal prose only (D6). All money-touching decisions MUST be deterministic code.

#### Scenario: Trade proceeds without LLM
- **WHEN** the journal LLM is unavailable and a valid signal passes the fee filter and Risk Engine
- **THEN** the trade still executes or skips based on deterministic code only

### Requirement: Journal entry WebSocket push
Every persisted journal entry MUST also publish a `journal_entry` WebSocket event with payload `{ ts, type, tags[], body }` (API & DSL §WS).

#### Scenario: Journal entry pushed live
- **WHEN** the loop writes a journal entry (executed, skipped, risk_veto, quote_skip, or status)
- **THEN** a `journal_entry` WebSocket event is pushed with the entry's fields
- **AND** the entry is also persisted to SQLite

### Requirement: Active config reload
After `PUT …/watchlist` commits a new versioned config, the running loop MUST reload `watchlist`, `config_version_id`, and `RiskEngine` from the new active config. Open positions and cash MUST carry over unchanged.

#### Scenario: Watchlist commit updates live loop
- **GIVEN** a running paper loop with an open position
- **WHEN** the user commits a new watchlist via `PUT …/watchlist`
- **THEN** subsequent ticks use the new watchlist and config version for attribution
- **AND** existing positions and cash are unchanged

### Requirement: Position sizing budget
While flat, the entry budget MUST be 90% of current equity expressed as USD notional (`notional_usd`). The loop MUST reject a buy if `notional + fill_cost` would exceed available cash.

#### Scenario: Affordability guard
- **GIVEN** a buy order with `notional_usd` and estimated fill cost
- **WHEN** `notional + fill_cost > cash`
- **THEN** the order is skipped and journaled
- **AND** no fill is applied to the portfolio

