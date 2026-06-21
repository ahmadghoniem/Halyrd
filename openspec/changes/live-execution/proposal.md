## Why

Halyrd's pitch is that an agent proves risk discipline on paper, then graduates to real capital under the same code path (Architecture §1, §2). Today only the paper half exists: `PaperExecutor` fills against a deterministic replay feed, and the contract has `promote`/`demote`/`kill-switch` and the `twak_block`/`quote_rejected`/`promotion`/`demotion` WS events reserved but unimplemented (`openspec/specs/api/spec.md`, marked deferred). Change #2b builds the other half — `LiveExecutor` signing real BSC swaps via TWAK, the TWAK-backed `QuoteVerifier` that replaces the replay feed in live mode, the physics-layer veto (`twak_block`), and the promote/demote/kill state machine — so the agent can actually trade the live competition window (Jun 22–28) without weakening any paper-mode invariant.

**Dependency:** this change is authored against the **flat, single-agent** REST/WS surface and schema (`/agent`, `/equity`, `/risk/blocks`, `WS /ws`, no `agent_id` column) introduced by the sibling change `single-agent`. `single-agent` must land (be applied and archived) before `live-execution` is implemented — its `tasks.md` groups 3–6 (flatten REST/WS, contract regen, docs) are not yet ticked as of this proposal. All paths, table shapes, and WS event names below assume that surface, not the still-canonical `/agents/current` shape in `openspec/specs/`.

## What Changes

- **Add `LiveExecutor`** implementing the existing `Executor` protocol (`market_mode`, `quote`, `execute`, `portfolio`) with **local signing — keys never leave the machine.** It is wired interchangeably with `PaperExecutor`; which one is active is config/phase-driven, and neither the `SignalEngine` nor the Risk Engine can tell which is in play (Architecture §2).
- **MODIFY `execution`** — replace the replay-backed `QuoteVerifier` with a **TWAK `--quote-only`-backed** implementation behind the same `QuoteVerifier` interface when the agent is in LIVE phase; the replay feed remains the verifier for PAPER phase and all tests. Add the **`twak_block`** physics-layer veto path (parallel to `risk_veto`, `layer: physics`) and wire `quote_rejected` onto the live WebSocket push (it was journaled-only in the Spine).
- **MODIFY `risk-engine`** — add live demotion/lockout state transitions (daily-DD breach → live lockout until next UTC day, paper continues; max-DD breach → demote to paper, requires manual `RE_APPROVE` to re-promote) on top of the existing paper-only breach logging. Add the **`pre_check()`** fee-filter pre-stage — a cheap CMC-mid + static-cost gate that runs **before** a costed live quote is fetched, so a doomed-on-cost signal never pays for a TWAK quote.
- **MODIFY `api`** — promote the deferred action endpoints (`POST /promote`, `POST /demote`, `POST /kill-switch`) and WS events (`twak_block`, `quote_rejected`, `promotion`, `demotion`) from reserved-but-unimplemented to active, against the flat single-agent surface.
- **ADD `lifecycle`** (new capability) — the promote/demote/kill state machine and the append-only `lifecycle_events` table (`PROMOTE | DEMOTE | RE_APPROVE | KILL`), deferred from paper-loop S3. Kill-switch semantics: revoke the `twak_session` and halt new entries; existing on-chain state is left as-is (no forced unwind).
- **Add TWAK allowlist ⊇ watchlist re-sync** (Architecture §3.5) — re-synced at agent spawn and on watchlist commit (`PUT /watchlist`), never per trading cycle.
- **New external dependency:** TWAK CLI (subprocess) + BSC mainnet RPC for live quoting/signing. CI and the test suite never call out to either — TWAK is mocked, matching the existing replay-feed determinism contract.

## Capabilities

### New Capabilities
- `lifecycle`: promote / demote / kill-switch state machine (PAPER ↔ ELIGIBLE → LIVE ↔ DEMOTED, daily-DD lockout), the append-only `lifecycle_events` log, and kill-switch semantics (revoke `twak_session`, halt entries).

### Modified Capabilities
- `execution`: the `QuoteVerifier interface, replay-backed in the Spine` requirement is modified to add a TWAK `--quote-only`-backed implementation active in LIVE phase (replay stays for PAPER/tests); adds the `LiveExecutor` requirement and the `twak_block` physics veto.
- `risk-engine`: the `Paper-breach logging continues trading` requirement is modified to add live demotion/lockout transitions; adds the `pre_check()` fee-filter pre-stage requirement.
- `api`: the `Action endpoints` and `WebSocket live stream (Spine subset)` requirements are modified to make promote/demote/kill-switch and `twak_block`/`quote_rejected`/`promotion`/`demotion` active rather than deferred.

## Impact

- **Code (none written by this proposal — for the eventual `tasks.md` executor):** `apps/api/src/halyrd_api/execution.py` (`LiveExecutor`), `quotes.py` (TWAK-backed verifier), `risk.py` (demotion/lockout, `pre_check`), a new `lifecycle.py` (state machine) and `store.py` migration (`lifecycle_events` table), `api.py` (promote/demote/kill-switch handlers), `ws.py` (new event pushes), `seed.py`/loop wiring (allowlist re-sync hook).
- **Contract:** `apps/api/openapi.json` + `packages/api-types/src/schema.ts` regenerated once promote/demote/kill-switch are real handlers.
- **External:** TWAK CLI binary + BSC mainnet RPC URL + signing key, scoped to `apps/api/.env` (never committed). No network/chain calls in CI — TWAK is mocked in all tests.
- **Depends on:** `single-agent` (flat REST/WS surface, no `agent_id`) must be applied and archived first. This proposal does not touch `single-agent`'s tree or branch.
- **Out of scope:** see design.md — #2a identity/ERC-8004, futures executor (D20), QuoterV2/Smart Router cross-check, multi-agent fleet (D10), strategy authoring, and any edits to `apps/api` code or the `single-agent` change itself.
