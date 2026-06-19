## ADDED Requirements

### Requirement: TanStack Start app shell
`apps/dashboard` MUST be migrated from the Vite scaffold to **TanStack Start** (locked target, D17) and default to the dark Rewynd theme tokens from `@repo/ui` (Frontend §10). Only the agent zone is in scope this slice; research/fleet routes are deferred.

#### Scenario: Dark theme on load
- **WHEN** the app loads with no saved preference
- **THEN** the dark theme tokens are applied

### Requirement: Dashboard equity curve
Route `/` MUST render a Recharts equity curve from `GET /agents/current/equity` with phase shading, and MUST update live on the `snapshot` WebSocket event without a full page reload (Frontend §4.1).

#### Scenario: Live WS update
- **WHEN** a `snapshot` WebSocket event arrives
- **THEN** the equity curve appends the point without a full page reload

### Requirement: Journal feed
The `/` dashboard MUST render the journal entries from `GET /agents/current/journal` in reverse-chronological order with tag chips, appending live on the `journal_entry` event (Frontend §4.3). The journal is a panel within the dashboard, not a separate route.

#### Scenario: Journal append on event
- **WHEN** a `journal_entry` WebSocket event arrives
- **THEN** the new entry appears at the top of the feed with its tag chip

### Requirement: KPI strip from canonical Metrics
The dashboard MUST render a KPI strip from the canonical `Metrics` shape (`net_return_pct`, `max_drawdown_pct`, `expectancy`, `trades_per_day`, `win_rate`, `ratio_avg_win_loss`); `trades_per_day` is displayed only, never a gate (Architecture §3.12; capability `metrics`).

#### Scenario: KPI strip fields
- **WHEN** the dashboard loads the KPI strip for the active run
- **THEN** the six canonical metric fields are displayed

### Requirement: Watchlist spawn picker
The dashboard MUST present a watchlist selection step as a panel/modal within the agent zone (not a separate route) that lists the liquidity-ranked candidates from `GET /agents/current/watchlist/candidates`, shows the recommended presets, and lets the user pick how many tokens to watch (3–5) or accept a preset; confirming MUST commit the selection via `PUT /agents/current/watchlist` as a new versioned config (Frontend spawn flow, §4.1). The agent's seeded recommended-preset default MUST let the dashboard render without forcing the picker first.

#### Scenario: Picker offers ranked candidates and presets
- **WHEN** the user opens the watchlist picker
- **THEN** liquidity-ranked candidates and at least one recommended preset are shown
- **AND** the user can choose between 3 and 5 tokens or accept a preset

#### Scenario: Default lets the dashboard load without picking
- **WHEN** the dashboard loads for a freshly seeded agent
- **THEN** the recommended-preset default watchlist is active and the dashboard renders without requiring the picker

### Requirement: PAPER status badge
The global header MUST show the status badge; in the Spine the agent is PAPER, badge copy "Forward testing" (Frontend §2). State MUST come from `GET /agents/current` and update on the `status_change` event via the agent store.

#### Scenario: Paper default
- **WHEN** the agent is paper-trading and the dashboard loads
- **THEN** the badge shows PAPER with copy "Forward testing"
