## ADDED Requirements

### Requirement: Executor protocol
`PaperExecutor` MUST implement the `Executor` protocol (`market_mode`, `quote`, `execute`, `portfolio` per API & DSL §1) so a future `LiveExecutor` is interchangeable and the brain cannot tell which mode is active (Architecture §2). On spot, `SHORT` orders MUST be rejected.

#### Scenario: Spot rejects SHORT
- **WHEN** an order with side SHORT reaches the spot `PaperExecutor`
- **THEN** the order is rejected

### Requirement: PaperExecutor pessimistic fill model
`PaperExecutor` MUST fill on the verified quote using the pessimistic model — `fill_price = exec_price × (1 + slippage_bps/1e4)` (worse side per buy/sell), `fill_cost = notional × fee_bps/1e4 + gas_usd` — and MUST NEVER fill at CMC/replay mid (API & DSL §1).

#### Scenario: Paper fill honesty
- **WHEN** `PaperExecutor` executes a BUY from a `VerifiedQuote`
- **THEN** `fill_price` is worse than `exec_price` by `slippage_bps`
- **AND** `fill_cost` includes `fee_bps` and `gas_usd` from the quote

### Requirement: QuoteVerifier interface, replay-backed in the Spine
The system MUST call a standalone `QuoteVerifier` collaborator returning a `VerifiedQuote` (API & DSL §1). In the Spine the verifier is backed by a **deterministic replay feed** (seeded prices, fee tiers, gas, block age) so the loop runs offline and tests are deterministic; the real source — TWAK `--quote-only` — lands in Change #2b behind the same interface.

#### Scenario: Replay quote drives paper fill
- **WHEN** the loop requests a quote for a watchlist pair
- **THEN** the replay-backed verifier returns a `VerifiedQuote` with `exec_price`, `fee_bps`, `gas_usd`, `block_number`, and `block_age_s`
- **AND** the `PaperExecutor` fills against that quote

### Requirement: Skip-and-journal on quote failure
On quote divergence beyond `max_quote_divergence_bps` or block age beyond `max_block_age_s`, the agent MUST skip and journal and MUST NOT fall back to CMC/replay mid; the corresponding `quote_rejected` reason (`divergence` | `stale` | `liquidity`) and error code (`QUOTE_DIVERGENCE` | `QUOTE_STALE` | `INSUFFICIENT_LIQUIDITY`) MUST be recorded (API & DSL §1, §4).

#### Scenario: Divergence skip
- **WHEN** the verified price diverges from mid beyond `max_quote_divergence_bps`
- **THEN** the agent skips and journals the rejection
- **AND** no fill is produced and no fallback to mid occurs
