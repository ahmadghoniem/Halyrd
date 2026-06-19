# API

## Purpose
REST and WebSocket contract between apps/api and apps/dashboard at fleet-ready /agents/{id}/ paths. Contract seed (D22): this is the full locked surface; per-slice changes implement subsets (the Spine serves equity/trades/journal + risk_veto; promote/demote/kill + twak_block/quote_rejected land in Change #2b). Full request/response shapes and error codes live in docs/API & DSL Reference §4 — do not duplicate them here.

## Requirements

### Requirement: Fleet-ready resource paths
All agent resources MUST use /agents/{id}/ with /agents/current aliasing the seeded hackathon agent.

#### Scenario: Current agent alias
- **WHEN** GET /agents/current is called with one seeded agent
- **THEN** the response matches GET /agents/{seed_id}

### Requirement: Read endpoints
The API MUST expose equity, trades, journal, evaluation, risk objectives, risk blocks, config versions, and identity per API and DSL Reference section 4.

#### Scenario: Equity history
- **WHEN** GET /agents/current/equity is called with from, to, and interval
- **THEN** EquitySnapshot array is returned with ts, equity, phase, dd_from_peak

### Requirement: Action endpoints
The API MUST support promote, demote, and kill-switch via REST POST with confirmations echoed on WebSocket.

#### Scenario: Promote not eligible
- **WHEN** POST /agents/current/promote is called without ELIGIBLE and without force
- **THEN** response is 409 NOT_ELIGIBLE

#### Scenario: Kill switch
- **WHEN** POST /agents/current/kill-switch is called with valid confirm string
- **THEN** twak_session is revoked

### Requirement: WebSocket live stream
WS /ws/agents/{id} MUST push snapshot, trade, journal_entry, risk_veto, twak_block, quote_rejected, promotion, demotion, and status_change.

#### Scenario: Snapshot push
- **WHEN** an hourly equity snapshot is written and a client is subscribed
- **THEN** a snapshot event is pushed with ts, equity, phase, dd_from_peak, daily_dd_used

### Requirement: OpenAPI type generation
The API MUST publish an OpenAPI schema consumed by packages/api-types codegen (D17).

#### Scenario: Types package build
- **WHEN** api-types build runs against the exported OpenAPI schema
- **THEN** TypeScript types match REST response shapes

### Requirement: Localhost WS auth
WebSocket on localhost MUST be open without token for hackathon single-user local dev.

#### Scenario: Local subscribe
- **WHEN** dashboard on localhost:3000 connects to localhost:8000/ws/agents/current
- **THEN** subscription succeeds without Authorization header
