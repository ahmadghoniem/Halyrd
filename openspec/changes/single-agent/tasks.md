# Tasks — single-agent

Build group by group. A task is done only when its named acceptance check passes; tick `- [ ]` → `- [x]` and commit after each green group. All `pytest` commands run from `apps/api`.

## 1. Persistence — drop `agent_id` from the schema

- [x] 1.1 In `store.py`, rewrite `MIGRATIONS`: keep the `agents` table; remove the `agent_id` column + FK from `config_versions`, `trades`, `equity_snapshots`, `journal`, `risk_blocks`; change `evaluation_state` to a singleton (`id INTEGER PRIMARY KEY CHECK (id = 1)`, no `agent_id`).
- [x] 1.2 In `store.py`, drop the `agent_id` parameter from every method (`create_config_version`, `get_config_versions`, `insert_trade`, `get_trades`, `insert_equity_snapshot`, `get_equity_snapshots`, `insert_journal_entry`, `get_journal_entries`, `insert_risk_block`, `get_risk_blocks`, all `evaluation_state` methods); update the SQL and the `_row_to_*` mappers; have the `evaluation_state` methods target the `id = 1` row. Keep the `agents` methods (`create_agent`/`get_agent`/`set_active_config_version`/`heartbeat`) — they operate on the single row.
- [x] 1.3 In `models.py`, remove the `agent_id` field from `ConfigVersion`.
- [x] 1.4 In `seed.py`, drop the `agent_id` threading from the config-version / evaluation-state calls (still create the one `agents` row; `SEED_AGENT_ID` stays as the singleton's id).
- [x] 1.5 Update `tests/test_store.py` to the new signatures (no `agent_id` args; assert the dependent tables have no `agent_id` column and `agents` has exactly one row).
- [x] 1.6 **Acceptance:** `uv run pytest tests/test_store.py -q` green.

## 2. Loop + app wiring

- [x] 2.1 In `loop.py`, remove the `agent_id` constructor arg/field and pass-through to store calls.
- [x] 2.2 In `main.py`, update the lifespan + `PaperLoop` construction to not pass `agent_id`; keep seeding the single agent and reloading the active config.
- [x] 2.3 Update `tests/test_loop.py` to construct `PaperLoop` without `agent_id`.
- [x] 2.4 **Acceptance:** `uv run pytest tests/test_loop.py -q` green.

## 3. Flatten the REST + WS surface

- [x] 3.1 In `api.py`, change the router prefix from `/agents/current` to flat root; move the current-agent route to `GET /agent`; remove `get_agent_id()` and the `get_agent_id()` call sites.
- [x] 3.2 In `ws.py`, change the WebSocket route from `/ws/agents/current` to `/ws`.
- [x] 3.3 Update `tests/test_api.py` to the flat paths (`/agent`, `/equity`, `/trades`, `/journal`, `/evaluation`, `/risk/blocks`, `/watchlist/candidates`, `/watchlist`, `/config/versions`, `/ws`).
- [x] 3.4 **Acceptance:** `uv run pytest tests/test_api.py -q` green.

## 4. Full suite + contract regen

- [x] 4.1 Delete the stale local DB (`rm -f apps/api/halyrd.db`) so the next boot reseeds against the new schema.
- [x] 4.2 **Acceptance:** full `uv run pytest -q` green. (31 passed)
- [x] 4.3 Re-export the OpenAPI schema to `apps/api/openapi.json` (`uv run python -c "import json; from halyrd_api.main import app; print(json.dumps(app.openapi(), indent=2))" > openapi.json`); verify no `/agents`, `/agents/{id}`, or `/agents/current` path remains. (verified: 0 `/agents` paths)
- [x] 4.4 Regenerate the typed bridge: `pnpm --filter @repo/api-types generate`; confirm `packages/api-types/src/schema.ts` reflects the flat paths.

## 5. Docs — drop the fleet framing

- [x] 5.1 `AGENTS.md`: replace the "Every DB table carries `agent_id` (fleet-shaped schema…)" line with the single-agent reality; fix any `/agents/current` mentions to the flat surface.
- [x] 5.2 `docs/Halyrd — Architecture.md` §4: remove the `POST /agents`, `GET /agents`, `GET /agents/{id}`, `PATCH /agents/{id}/config`, `WS /ws/agents/{id}` surface; restate addressing as flat single-agent; keep D10 (fleet) as the parked future without implying it shapes today's schema.
- [x] 5.3 `docs/API & DSL Reference.md` §2 (data model) + §4 (API surface): drop `agent_id` from the data model and re-point the API surface to flat paths.
- [x] 5.4 `docs/ROADMAP.md`: amend the "Built now" line that reads "fleet-shaped schema (`agent_id` everywhere…)" to the single-agent schema (`agents` singleton); leave the post-hackathon Fleet section intact.

## 6. Validate + commit

- [x] 6.1 `openspec validate single-agent --strict` passes.
- [x] 6.2 Commit the change on a `single-agent` branch (not `main`), grouping by the green groups above.
