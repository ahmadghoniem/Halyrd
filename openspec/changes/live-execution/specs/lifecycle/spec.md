## ADDED Requirements

### Requirement: Promote / demote / re-approve state machine
The system MUST maintain an agent phase state machine: `PAPER → ELIGIBLE → LIVE`, with `LIVE → DEMOTED` on a max-drawdown breach and a daily-drawdown **lockout** sub-state within LIVE. Promotion to LIVE MUST require ELIGIBLE (or an explicit `force`). A demoted agent MUST require a manual `RE_APPROVE` before it can be promoted again. Eligibility remains a signal only — it MUST NOT auto-promote. Every transition MUST be journaled.

#### Scenario: Promote requires eligibility
- **WHEN** a promote is requested while the agent is not ELIGIBLE and no force is given
- **THEN** the promotion is refused and the agent stays in its current phase

#### Scenario: Demote then re-approve
- **GIVEN** a LIVE agent demoted to PAPER by a max-DD breach
- **WHEN** a promote is requested before any `RE_APPROVE`
- **THEN** the promotion is refused until `RE_APPROVE` is recorded

### Requirement: Append-only lifecycle_events log
The system MUST persist an append-only `lifecycle_events` table recording every `PROMOTE | DEMOTE | RE_APPROVE | KILL` with timestamp, the rule that fired (if any), and an optional `tx_hash`. The table MUST be single-agent-shaped (no `agent_id` column), consistent with the `single-agent` schema.

#### Scenario: Transition appends an event
- **WHEN** the agent promotes, demotes, re-approves, or is killed
- **THEN** a matching row is appended to `lifecycle_events` with its kind, ts, and rule/tx_hash where applicable
- **AND** the table carries no `agent_id` column

### Requirement: Kill switch revokes the live session
A kill switch MUST, on a valid confirmation, revoke the active `twak_session` and halt new entries immediately. Existing on-chain positions MUST be left as-is (no forced unwind). The kill MUST be recorded as a `KILL` lifecycle event and pushed over WebSocket.

#### Scenario: Kill halts entries without unwinding
- **WHEN** the kill switch is confirmed
- **THEN** the `twak_session` is revoked and no new entries are taken
- **AND** existing positions are not force-closed
- **AND** a `KILL` lifecycle event is recorded
