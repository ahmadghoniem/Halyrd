## MODIFIED Requirements

### Requirement: SQLite persistence
The system SHALL persist the agent, trades, hourly equity snapshots, journal entries, risk blocks, evaluation state, and versioned configs in SQLite. The schema SHALL be single-agent: an `agents` table holding exactly one row (the seeded agent's identity/status, retained as the seam for Change #2a on-chain identity), and the dependent tables (`config_versions`, `evaluation_state`, `trades`, `equity_snapshots`, `journal`, `risk_blocks`) SHALL NOT carry an `agent_id` column or foreign key. `evaluation_state` SHALL hold exactly one row. The hackathon build SHALL seed exactly one agent. The previously documented `GET /agents` collection endpoint (never implemented) is removed from the contract; single-agent resolution is served by `GET /agent` (see the `api` spec).

#### Scenario: Trade roundtrip
- **WHEN** a completed paper trade is written to the store
- **THEN** `GET /trades` returns it with `phase=paper`

#### Scenario: Single-agent schema
- **WHEN** the migrated schema is inspected
- **THEN** the dependent tables have no `agent_id` column
- **AND** the `agents` table holds exactly one row
