## ADDED Requirements

### Requirement: Fee-filter pre_check pre-stage (live)
In LIVE phase a cheap `pre_check()` pre-stage MUST run **before** a costed live quote is fetched: using CMC mid and static cost estimates, it MUST reject a signal whose expected edge cannot clear the estimated fee + gas + slippage, so a doomed-on-cost signal never pays for a TWAK quote. A rejection MUST be journaled. `pre_check()` MUST be conservative — it MUST NOT reject a signal that the full fee filter would have passed. In PAPER phase (free replay quotes) `pre_check()` MAY be a no-op.

#### Scenario: Doomed signal skips the live quote
- **GIVEN** a LIVE signal whose expected edge is below the static cost estimate
- **WHEN** `pre_check()` runs
- **THEN** the signal is skipped and journaled before any TWAK quote is requested
- **AND** no TWAK `--quote-only` call is made for that signal

#### Scenario: pre_check never over-rejects
- **GIVEN** a signal that the full fee filter on the verified quote would pass
- **WHEN** `pre_check()` runs on the same signal
- **THEN** `pre_check()` does not reject it

## MODIFIED Requirements

### Requirement: Paper-breach logging continues trading
In PAPER mode a drawdown breach MUST be logged and journaled while the agent keeps paper-trading (no status change). In LIVE mode drawdown breaches MUST drive state transitions (Architecture §3.4 live column): a **daily-drawdown** breach MUST trigger a **live lockout** — new entries are halted until the next UTC day while existing positions are left as-is — and a **max-drawdown** breach MUST **demote** the agent to PAPER, which requires a manual `RE_APPROVE` before it can be promoted again. Every such transition MUST be journaled and recorded in `lifecycle_events`.

#### Scenario: Max-DD breach on paper keeps practising
- **WHEN** a PAPER agent's equity snapshot breaches `max_drawdown_pct`
- **THEN** the breach is logged and journaled and the config run is marked failed
- **AND** the agent continues paper-trading (no status change)

#### Scenario: Daily-DD breach in live locks out for the day
- **WHEN** a LIVE agent breaches `daily_drawdown_pct`
- **THEN** new entries are halted until the next UTC day and the lockout is journaled
- **AND** existing positions are left as-is

#### Scenario: Max-DD breach in live demotes to paper
- **WHEN** a LIVE agent breaches `max_drawdown_pct`
- **THEN** the agent is demoted to PAPER and a `DEMOTE` lifecycle event is recorded
- **AND** re-promotion requires a manual `RE_APPROVE`
