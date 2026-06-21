## Why

Halyrd is a single-agent product, but the backend is framed and built "fleet-shaped": every DB table carries an `agent_id` (always the one seeded agent), REST resources are nested under an `/agents/current` prefix, and the Architecture doc (§4) advertises a speculative fleet surface (`POST /agents`, `GET /agents`, `GET /agents/{id}`, `PATCH /agents/{id}/config`) that was never implemented. The `api` spec already declared `/agents/current` canonical and deferred `/agents/{id}`, but the schema and docs never followed through. The fleet shape is YAGNI noise that taxes every query, store signature, and route; a real multi-agent fleet remains parked post-hackathon (D10).

## What Changes

- **BREAKING — flatten the REST/WS surface.** Drop the `/agents/current` prefix to flat root resources: `GET /agent`, `GET /equity`, `GET /trades`, `GET /journal`, `GET /evaluation`, `GET /risk/objectives`, `GET /risk/blocks`, `GET /watchlist/candidates`, `PUT /watchlist`, `GET /config/versions`, and `WS /ws` (was `WS /ws/agents/current`).
- **BREAKING — strip `agent_id` from persistence.** Drop the `agent_id` column + FK from the six dependent tables (`config_versions`, `evaluation_state`, `trades`, `equity_snapshots`, `journal`, `risk_blocks`); `evaluation_state` collapses to a singleton row. Retain `agents` as a **1-row singleton identity table** (status / phase / market_mode / last_heartbeat / active_config_version_id) because Change #2a (ERC-8004 identity) is per-agent. Remove the `get_agent_id()` / `SEED_AGENT_ID` threading from `store.py`, `seed.py`, `loop.py`, `api.py`, `main.py`, and the `ConfigVersion.agent_id` model field.
- **Remove the speculative fleet REST surface** from the docs (Architecture §4: `POST /agents`, `GET /agents`, `GET /agents/{id}`, `PATCH /agents/{id}/config`, `WS /ws/agents/{id}`) and the **unbuilt** `agent-core` spec scenario "Single seeded agent" that references a `GET /agents` endpoint that was never implemented.
- **Regenerate the frozen contract:** rebuild `apps/api/openapi.json` and `packages/api-types/src/schema.ts` off the flattened surface.
- No money-path behavior change — this is a pure addressing + persistence refactor.

## Capabilities

### New Capabilities
<!-- none — this change modifies existing contracts only -->

### Modified Capabilities
- `api`: single-agent addressing changes from the `/agents/current` prefix to flat root resources; the WS path becomes `/ws`; the deferred `/agents/{id}` fleet routing is removed from the contract surface rather than "deferred".
- `agent-core`: the SQLite persistence requirement drops "every table carrying `agent_id` (fleet-shaped)" in favor of a single-agent schema with an `agents` singleton; the unbuilt `GET /agents` scenario is removed; the "Trade roundtrip" scenario path `GET /agents/current/trades` becomes `GET /trades`.

## Impact

- **Code:** `apps/api/src/halyrd_api/` — `store.py` (migrations, signatures, row mappers), `api.py` (router prefix + handlers), `ws.py` (route), `seed.py`, `main.py` (lifespan + loop wiring), `loop.py` (`agent_id` usage), `models.py` (`ConfigVersion.agent_id`). Tests: `test_api.py`, `test_store.py`, `test_loop.py`.
- **Contract:** `apps/api/openapi.json` + `packages/api-types/src/schema.ts` regenerated (breaking path change).
- **Docs (non-spec):** `AGENTS.md` (the `agent_id`-everywhere line + `/agents/current` mentions), `docs/Halyrd — Architecture.md` §4 + D10 framing, `docs/API & DSL Reference.md` §2 / §4, `docs/ROADMAP.md` (the "fleet-shaped schema" line).
- **Downstream (coordination only — not edited by this change):** the separate `halyrd-front` repo and the in-repo `dashboard` change (0/16, not started) consume `/agents/current/*` paths and must re-point to the flat surface when they build. Flagged as migration impact; their specs are not rewritten here.

## Out of Scope

- Actual multi-agent fleet — `POST /agents` for real, per-agent wallet/identity isolation, fleet UI, desk-manager ranking (D10, post-hackathon). The `agents` singleton is preserved only as the seam to receive it later.
- Change #2a identity / ERC-8004 registration (separate change; this change just keeps the `agents` row that #2a will populate).
- Change #2b live execution (`LiveExecutor`, kill switch, `lifecycle_events`, promote/demote).
- Rewriting the `halyrd-front` repo or the in-repo `dashboard` change's specs/tasks.
