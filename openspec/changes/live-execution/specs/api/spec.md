## MODIFIED Requirements

### Requirement: Action endpoints
The API MUST implement promote, demote, and kill-switch as live flat-path REST POST handlers, with confirmations echoed on WebSocket. `POST /promote` MUST require ELIGIBLE (or an explicit `force`), transition the agent to LIVE, and record a `PROMOTE` lifecycle event. `POST /demote` MUST return the agent to PAPER and record a `DEMOTE` event. `POST /kill-switch` MUST require a valid confirm string, revoke the `twak_session`, halt new entries, and record a `KILL` event.

#### Scenario: Promote not eligible
- **WHEN** POST /promote is called without ELIGIBLE and without force
- **THEN** response is 409 NOT_ELIGIBLE

#### Scenario: Promote eligible goes live
- **WHEN** POST /promote is called while ELIGIBLE
- **THEN** the agent transitions to LIVE, a `PROMOTE` lifecycle event is recorded, and a `promotion` WebSocket event is pushed

#### Scenario: Kill switch
- **WHEN** POST /kill-switch is called with a valid confirm string
- **THEN** the `twak_session` is revoked, new entries are halted, and a `KILL` lifecycle event is recorded

### Requirement: WebSocket live stream (Spine subset)
WS /ws MUST push snapshot, trade, journal_entry, risk_veto, and status_change, and in live execution MUST also push `twak_block`, `quote_rejected`, `promotion`, and `demotion`.

#### Scenario: Snapshot push
- **WHEN** an hourly equity snapshot is written and a client is subscribed
- **THEN** a snapshot event is pushed with ts, equity, phase, dd_from_peak, daily_dd_used

#### Scenario: Live physics and lifecycle events push
- **WHEN** a `twak_block` physics veto, a `quote_rejected`, or a promote/demote transition occurs
- **THEN** the matching `twak_block` | `quote_rejected` | `promotion` | `demotion` WebSocket event is pushed to subscribed clients
