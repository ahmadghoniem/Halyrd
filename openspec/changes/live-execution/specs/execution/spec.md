## ADDED Requirements

### Requirement: LiveExecutor via TWAK with local signing
The system MUST provide a `LiveExecutor` implementing the `Executor` protocol (`market_mode`, `quote`, `execute`, `portfolio`) that signs and submits real BSC swaps via TWAK with **local signing — the signing key MUST never leave the machine** (held in `apps/api/.env`, never committed). `LiveExecutor` MUST be interchangeable with `PaperExecutor`: which one is active is config/phase-driven, and neither the `SignalEngine` nor the Risk Engine may observe which mode is in play (Architecture §2). On spot, `SHORT` orders MUST be rejected. A fill MUST be produced only from a `VerifiedQuote` (never CMC/replay mid) using the same pessimistic cost model as paper.

#### Scenario: Live fill from verified quote
- **GIVEN** the agent is in LIVE phase with a valid `VerifiedQuote` for a watchlist pair
- **WHEN** `LiveExecutor.execute()` runs
- **THEN** the swap is signed locally and submitted via TWAK
- **AND** the resulting `Fill` reflects the quote's `exec_price`, `fee_bps`, and `gas_usd`, never CMC/replay mid

#### Scenario: Interchangeable behind the protocol
- **WHEN** the loop is wired with `LiveExecutor` instead of `PaperExecutor`
- **THEN** the `SignalEngine` and Risk Engine code paths are unchanged
- **AND** a spot `SHORT` order is still rejected

### Requirement: TWAK physics-layer veto (twak_block)
Before a live order is submitted, TWAK physics checks (e.g. revert simulation, slippage/limit guards) MUST be able to veto the order. A veto MUST be recorded under `risk/blocks` with `layer: physics` and rule `twak_block`, journaled, and pushed over WebSocket as `twak_block`. A physics veto MUST NOT fall back to a mid-price fill.

#### Scenario: Physics veto blocks the order
- **GIVEN** a live order whose TWAK simulation fails the physics check
- **WHEN** the executor attempts submission
- **THEN** the order is not submitted and no fill is produced
- **AND** a `risk/blocks` row is written with `layer: physics` and rule `twak_block`
- **AND** a `twak_block` WebSocket event is pushed and the action is journaled

### Requirement: TWAK allowlist ⊇ watchlist re-sync
The TWAK allowlist MUST be a superset of the active watchlist. It MUST be re-synced at agent spawn and on watchlist commit (`PUT /watchlist`), and MUST NOT be re-synced on the per-trading-cycle money path (Architecture §3.5).

#### Scenario: Allowlist re-syncs on watchlist commit
- **WHEN** a new watchlist is committed via `PUT /watchlist`
- **THEN** the TWAK allowlist is re-synced to cover every watchlist symbol
- **AND** no allowlist re-sync occurs during a normal trading cycle

## MODIFIED Requirements

### Requirement: QuoteVerifier interface, replay-backed in the Spine
The system MUST call a standalone `QuoteVerifier` collaborator returning a `VerifiedQuote` (API & DSL §1). In **PAPER** phase and in all tests the verifier is backed by a **deterministic replay feed** (seeded prices, fee tiers, gas, block age) so the loop runs offline and tests are deterministic. In **LIVE** phase the verifier is backed by **TWAK `--quote-only`**, behind the identical interface, returning the real `exec_price`, `fee_bps`, `gas_usd`, `block_number`, and `block_age_s`. The active backing is chosen by phase; the caller MUST NOT distinguish them. CI MUST NEVER call TWAK or a chain RPC — TWAK is mocked.

#### Scenario: Replay quote drives paper fill
- **WHEN** the loop requests a quote for a watchlist pair in PAPER phase
- **THEN** the replay-backed verifier returns a `VerifiedQuote` with `exec_price`, `fee_bps`, `gas_usd`, `block_number`, and `block_age_s`
- **AND** the `PaperExecutor` fills against that quote

#### Scenario: TWAK quote drives live fill
- **WHEN** the loop requests a quote for a watchlist pair in LIVE phase
- **THEN** the TWAK `--quote-only`-backed verifier returns a `VerifiedQuote` behind the same interface
- **AND** the `LiveExecutor` fills against that quote, never against CMC/replay mid

#### Scenario: Offline determinism preserved
- **WHEN** the test suite runs
- **THEN** no TWAK subprocess or chain RPC call is made
- **AND** quotes come from the seeded replay feed
