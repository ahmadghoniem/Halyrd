Build group by group. A task is done only when its named acceptance check passes; tick `- [ ]` → `- [x]` and commit after each green group. All `pytest` commands run from `apps/api`. This change depends on `single-agent` having landed (flat `/agent` route, `agents` singleton row) — do not start group 1 until that change is merged.

## 1. Schema — additive identity columns on the agents singleton

- [x] 1.1 In `store.py`, add an additive migration that adds nullable `erc8004_token_id TEXT` and `profile_uri TEXT` columns to the existing `agents` table (do not touch any other table or column; do not reintroduce `agent_id` anywhere).
- [x] 1.2 Add `Store` methods `set_agent_identity(token_id: str, profile_uri: str)` and ensure `get_agent()` / the `Agent` model surface the new fields (default `None`).
- [x] 1.3 Update `tests/test_store.py`: assert a freshly seeded agent has `erc8004_token_id is None` and `profile_uri is None`; assert `set_agent_identity(...)` persists and round-trips both fields.
- [x] 1.4 **Acceptance:** `uv run pytest tests/test_store.py -k identity -q` green.

## 2. bnbagent wrapper module (mocked SDK boundary)

- [x] 2.1 Add a thin wrapper module (e.g. `identity.py`) exposing a `register_agent()` function that calls the `bnbagent` SDK to register ERC-8004 identity on BSC testnet and returns `(token_id, profile_uri)`; read RPC URL + signer key from environment (`apps/api/.env`), never hardcoded.
- [x] 2.2 Wrap the SDK call so any exception (SDK error, RPC timeout, missing key) is caught and surfaced as a typed result/error rather than propagating, and is logged rather than raised into caller code paths that touch the scheduler loop.
- [x] 2.3 Add `tests/test_identity.py` with a mocked `bnbagent` client: (a) successful registration returns `(token_id, profile_uri)` and the test asserts no real network call is attempted (mock asserts call count, not live HTTP); (b) a mocked SDK failure is caught and does not raise.
- [x] 2.4 **Acceptance:** `uv run pytest tests/test_identity.py -q` green with network access disabled locally.

## 3. Registration is off the money path

- [x] 3.1 Confirm (and add a regression test if missing) that `loop.py`'s scheduler cycle never imports or calls the identity wrapper module — registration is triggered out-of-band (CLI script or admin-only action), not per tick.
- [x] 3.2 Add a test that runs one scheduler cycle with the identity wrapper mocked to always raise, and asserts the cycle still completes, a trade still executes/skips, and a journal entry is still written.
- [x] 3.3 **Acceptance:** `uv run pytest tests/test_loop.py -k identity -q` green.

## 4. GET /agent/identity endpoint

- [ ] 4.1 In `api.py`, add `GET /agent/identity` returning `{ erc8004_token_id, profile_uri, bscscan, track_record_url }` when registered; when `erc8004_token_id` is `None`, return 200 with `erc8004_token_id: null`, `profile_uri: null`, and no `bscscan` / `track_record_url` fields populated (explicit unregistered state, not a 404).
- [ ] 4.2 Derive the `bscscan` URL from the token id (+ configured ERC-8004 registry contract address / chain id) and the `track_record_url` from the existing dashboard base URL; do not persist either derived value.
- [ ] 4.3 Add `tests/test_api.py` cases: (a) `GET /agent/identity` before registration returns the unregistered shape; (b) after seeding the `agents` row with a token id + profile uri (via the store, no SDK call), the endpoint returns the populated shape with derived URLs.
- [ ] 4.4 **Acceptance:** `uv run pytest tests/test_api.py -k identity -q` green.

## 5. Full suite + contract regen

- [ ] 5.1 **Acceptance:** full `uv run pytest -q` green (no regressions in existing groups).
- [ ] 5.2 Re-export the OpenAPI schema to `apps/api/openapi.json` and confirm `GET /agent/identity` appears in the surface.
- [ ] 5.3 Regenerate the typed bridge: `pnpm --filter @repo/api-types generate`; confirm `packages/api-types/src/schema.ts` includes the new identity response shape.

## 6. Validate

- [ ] 6.1 `openspec validate identity --strict` passes.
