# API

## Purpose
REST and WebSocket contract between apps/api and apps/dashboard. Contract seed (D22): this is the full locked surface; per-slice changes implement subsets. The Spine uses `/agents/current` as the canonical address for the single seeded agent; fleet-ready `/agents/{id}` routing is deferred. The Spine serves equity/trades/journal + risk_veto + metrics-in-evaluation + config_versions; promote/demote/kill + twak_block/quote_rejected + PATCH /config land in later changes. Full request/response shapes and error codes live in docs/API & DSL Reference §4 — do not duplicate them here.
## Requirements
### Requirement: Single-agent canonical path
All agent resources in the Spine MUST be addressed at flat root paths (`/agent`, `/equity`, `/trades`, `/journal`, `/evaluation`, `/risk/...`, `/watchlist`, `/config/versions`), resolving to the single seeded hackathon agent. The `/agents/current` prefix and any fleet-ready `/agents/{id}` routing MUST NOT appear in the contract surface.

#### Scenario: Current agent resolves
- **WHEN** GET /agent is called
- **THEN** the response is the single seeded agent

#### Scenario: No agents collection
- **WHEN** the OpenAPI surface is inspected
- **THEN** no `/agents`, `/agents/{id}`, or `/agents/current` path is present

### Requirement: Read endpoints
The API MUST expose equity, trades, journal, evaluation, risk objectives, risk blocks, config versions, and identity at flat root paths per API and DSL Reference section 4.

#### Scenario: Equity history
- **WHEN** GET /equity is called with from, to, and interval
- **THEN** EquitySnapshot array is returned with ts, equity, phase, dd_from_peak

### Requirement: Action endpoints
The API MUST support promote, demote, and kill-switch via flat-path REST POST with confirmations echoed on WebSocket.

#### Scenario: Promote not eligible
- **WHEN** POST /promote is called without ELIGIBLE and without force
- **THEN** response is 409 NOT_ELIGIBLE

#### Scenario: Kill switch
- **WHEN** POST /kill-switch is called with valid confirm string
- **THEN** twak_session is revoked

### Requirement: WebSocket live stream (Spine subset)
WS /ws MUST push snapshot, trade, journal_entry, risk_veto, and status_change. twak_block, quote_rejected, promotion, and demotion are deferred to later changes.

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
- **WHEN** dashboard on localhost:3000 connects to localhost:8000/ws
- **THEN** subscription succeeds without Authorization header

