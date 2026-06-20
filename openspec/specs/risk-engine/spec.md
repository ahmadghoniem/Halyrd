# Risk Engine

## Purpose
Policy-layer pre-trade veto, paper-breach logging, consecutive-loss stand-aside, and eligibility signal for the PAPER agent. Live demotion/lockout deferred to Change #2b. Built in Change #1 (`paper-loop`).

## Requirements

### Requirement: Fee filter before risk
A fee filter MUST run before the Risk Engine on the verified quote (API & DSL §1): `check()` requires `expected_edge_usd > min_edge_cost_multiple × (fee_usd + gas_usd + slippage_usd)`. A blocked trade MUST be skipped with a journal entry explaining the fee rejection. (The cheap `pre_check()` pre-stage — a gate that avoids fetching a quote when quotes are costly — is a live-mode optimization added in Change #2b; with the Spine's free replay quotes it earns nothing.)

#### Scenario: Edge too small vs cost
- **WHEN** expected edge is below `min_edge_cost_multiple` times the verified total cost
- **THEN** the trade is skipped
- **AND** a journal entry records "edge too small vs cost"

### Requirement: Pre-trade policy veto
The Risk Engine MUST evaluate every costed order before execution and, when a configured rule would be breached, veto it and emit the `risk_veto` domain event — journaled, recorded under `risk/blocks` with `layer: policy`, pushed over WebSocket as `risk_veto`, and returned as `RISK_VETO` when a user action triggers it (Architecture §3.4).

#### Scenario: Veto emitted on rule breach (paper)
- **GIVEN** a PAPER agent with a tight daily-drawdown rule
- **WHEN** a proposed order would push daily drawdown past the configured limit
- **THEN** the order is vetoed and not executed
- **AND** a `risk/blocks` row is written with `layer: policy` naming the rule
- **AND** a `risk_veto` WebSocket event is pushed
- **AND** the matching journal entry names the rule

### Requirement: Paper-breach logging continues trading
In PAPER mode a drawdown breach MUST be logged and journaled while the agent keeps paper-trading; live demotion/lockout behavior is out of scope until live execution exists (Architecture §3.4 paper column; D1/D2 live behavior deferred to Change #2b).

#### Scenario: Max-DD breach on paper keeps practising
- **WHEN** a PAPER agent's equity snapshot breaches `max_drawdown_pct`
- **THEN** the breach is logged and journaled and the config run is marked failed
- **AND** the agent continues paper-trading (no status change in the Spine)

### Requirement: Consecutive-loss stand-aside
On reaching `max_consecutive_losses` the Risk Engine MUST stand aside (pause new entries for a cooldown) rather than size down (Architecture §3.4).

#### Scenario: Streak circuit-breaker
- **WHEN** `max_consecutive_losses` is reached and a new entry signal arrives
- **THEN** the order is vetoed until the cooldown completes

### Requirement: EvaluationConfig Balanced default
A new agent created without a custom config MUST carry a versioned EvaluationConfig using the Balanced thresholds **except `max_drawdown_pct=30`** (the hackathon live-window ceiling): `max_drawdown_pct=30`, `daily_drawdown_pct=8`, `max_consecutive_losses=4`, `eval_window_days=7`, `trade_floor=10`, `market_mode=spot`, `promotion_mode=manual` (Architecture §4.2, appendix schema). The profitability definition MUST be fixed across presets (D4). NB: 30% equals the *example* competition DQ threshold — keep the operative ceiling a margin below the confirmed DQ line.

#### Scenario: Balanced on spawn
- **WHEN** an agent is seeded without custom config
- **THEN** its EvaluationConfig has the values above (`max_drawdown_pct=30`) and `market_mode=spot`

### Requirement: Eligibility signal
The Risk Engine MUST compute an eligibility signal: ELIGIBLE when, over the evaluation window, there is positive expectancy after fees, at least `trade_floor` closed trades, and no max-drawdown breach; otherwise the state stays "Evaluating" and the window extends if the trade floor is unmet (D4). Eligibility is a signal only — it MUST NOT trigger any automatic action. `window_days_elapsed` MUST advance from `window_start` as whole UTC days elapse.

#### Scenario: Trade floor not met
- **WHEN** the window elapses with positive expectancy but closed trades below `trade_floor`
- **THEN** the state remains "Evaluating" and the window extends

#### Scenario: Window days advance
- **GIVEN** an agent with `window_start` set 3 UTC days ago
- **WHEN** eligibility is recomputed
- **THEN** `window_days_elapsed` is 3

### Requirement: Daily drawdown window
Daily drawdown MUST be measured from the UTC-day peak equity, not the all-time peak. The daily peak MUST reset at UTC midnight; `last_reset_ts` MUST be persisted in `evaluation_state`.

#### Scenario: Daily peak resets on UTC day rollover
- **GIVEN** a PAPER agent whose equity peaked yesterday and dropped today
- **WHEN** a new UTC day begins and the loop ticks
- **THEN** `daily_peak_equity` resets to the current equity
- **AND** `last_reset_ts` is updated
- **AND** daily drawdown is measured from today's peak, not yesterday's
