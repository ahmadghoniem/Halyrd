# Tasks — live-execution

Build group by group. A task is done only when its named acceptance test passes; tick `- [ ]` → `- [x]` and commit after each green group. All `pytest` commands run from `apps/api`. **TWAK and chain RPC are mocked in every test — no network/chain calls in CI.** Depends on `single-agent` (flat REST/WS surface, no `agent_id`) being applied and archived first.

## 1. Persistence — lifecycle_events + phase state

- [ ] 1.1 In `store.py`, add a single-agent-shaped `lifecycle_events` table (append-only: `id`, `kind` PROMOTE|DEMOTE|RE_APPROVE|KILL, `ts`, `rule`, `tx_hash`; no `agent_id`) + insert/list methods.
- [ ] 1.2 Persist the agent phase/sub-state needed for LIVE/DEMOTED/lockout transitions (extend the `agents` singleton / `evaluation_state` as needed).
- [ ] 1.3 **Acceptance:** `uv run pytest tests/test_store.py -q` green (lifecycle_events roundtrip; table has no `agent_id`).

## 2. TWAK-backed QuoteVerifier (live) behind the seam

- [ ] 2.1 Add a TWAK `--quote-only`-backed `QuoteVerifier` (subprocess wrapper) used in LIVE phase; replay verifier stays for PAPER/tests. Mock TWAK in tests.
- [ ] 2.2 Phase-select the verifier so the caller cannot distinguish; preserve skip-and-journal on divergence/stale/liquidity (no mid fallback).
- [ ] 2.3 **Acceptance:** `uv run pytest tests/test_quotes.py -q` green (mocked TWAK quote drives a live verify; offline determinism preserved).

## 3. LiveExecutor with local signing

- [ ] 3.1 Implement `LiveExecutor` (Executor protocol) signing/submitting via TWAK with local key from `apps/api/.env`; same pessimistic cost model; spot rejects SHORT; fills only from `VerifiedQuote`.
- [ ] 3.2 Wire executor selection by phase in the loop/app; brain + risk paths unchanged.
- [ ] 3.3 **Acceptance:** `uv run pytest tests/test_live_execution.py -q` green (mocked sign/submit; interchangeable behind protocol).

## 4. Physics veto + quote_rejected WS

- [ ] 4.1 Add the `twak_block` physics-layer veto path (revert sim / slippage guard); record under `risk/blocks` with `layer: physics`, journal, and push `twak_block` over WS. No mid fallback.
- [ ] 4.2 Promote `quote_rejected` from journaled-only to a WS push in live.
- [ ] 4.3 **Acceptance:** `uv run pytest tests/test_execution.py -q` green (physics veto blocks + pushes `twak_block`).

## 5. Risk — pre_check + live demotion/lockout

- [ ] 5.1 Add the conservative `pre_check()` pre-stage (CMC-mid + static cost) that runs before fetching a live quote; no-op in PAPER; must never over-reject.
- [ ] 5.2 Add LIVE transitions: daily-DD breach → lockout until next UTC day (positions left as-is); max-DD breach → demote to PAPER (requires RE_APPROVE). PAPER behavior unchanged.
- [ ] 5.3 **Acceptance:** `uv run pytest tests/test_risk.py -q` green (pre_check skip + no quote; live lockout + demote transitions).

## 6. Lifecycle state machine + allowlist re-sync

- [ ] 6.1 Implement the promote/demote/RE_APPROVE/kill state machine in a new `lifecycle.py`; append `lifecycle_events`; eligibility never auto-promotes.
- [ ] 6.2 Kill switch: revoke `twak_session`, halt entries, no forced unwind; record `KILL`.
- [ ] 6.3 TWAK allowlist ⊇ watchlist re-sync at spawn + on `PUT /watchlist`, never per cycle.
- [ ] 6.4 **Acceptance:** `uv run pytest tests/test_lifecycle.py -q` green.

## 7. API handlers + WS events

- [ ] 7.1 Implement `POST /promote` (409 NOT_ELIGIBLE without ELIGIBLE/force), `POST /demote`, `POST /kill-switch` (confirm string) as real handlers on the flat surface; push `promotion`/`demotion` over WS.
- [ ] 7.2 **Acceptance:** `uv run pytest tests/test_api.py -q` green (promote-not-eligible 409; promote→LIVE pushes `promotion`; kill revokes session).

## 8. Full suite + contract regen + validate

- [ ] 8.1 **Acceptance:** full `uv run pytest -q` green.
- [ ] 8.2 Re-export `apps/api/openapi.json` and regenerate `packages/api-types` (`pnpm --filter @repo/api-types generate`) with the new action endpoints + WS events.
- [ ] 8.3 `openspec validate live-execution --strict` passes.
- [ ] 8.4 Commit on a `live-execution` branch (not `main`), grouping by the green groups above.
