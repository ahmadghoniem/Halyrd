# Metrics

## Purpose
The canonical `Metrics` object — one shape, two consumers (backtest report card + live dashboard KPI strip) — so hypothetical and real are held to the identical yardstick (Architecture §3.12). Contract seed (D22); link to §3.12 for the authoritative field list, do not duplicate prose.

## Requirements

### Requirement: Single canonical Metrics shape
The system MUST expose exactly one `Metrics` shape consumed by both the backtest report card and the live dashboard KPI strip (Architecture §3.12). The two consumers MUST NOT define divergent metric sets.

#### Scenario: Same shape feeds both surfaces
- **WHEN** the live dashboard KPI strip and a backtest report card both render metrics
- **THEN** both read the same `Metrics` field set defined in Architecture §3.12

### Requirement: Canonical field set
`Metrics` MUST carry `net_return_pct`, `max_drawdown_pct`, `expectancy`, `trades_per_day`, `win_rate`, and `ratio_avg_win_loss` (`ret_dd`), plus an in-sample / OOS pair and the regime split per Architecture §3.12.

#### Scenario: KPI strip fields present
- **WHEN** the dashboard loads the KPI strip for an active evaluation run
- **THEN** the response includes `net_return_pct`, `max_drawdown_pct`, `expectancy`, `trades_per_day`, `win_rate`, and `ratio_avg_win_loss`

### Requirement: trades_per_day is displayed, not gated
`trades_per_day` MUST be a displayed metric only and MUST NOT gate any product behavior — the app is capital-agnostic (D5); the competition activity rule is the user's concern, never a built-in block.

#### Scenario: No activity gate
- **WHEN** `trades_per_day` is below the competition's ≥1/day guidance
- **THEN** the metric is shown as-is
- **AND** no promotion, eligibility, or UI flow is blocked because of it
