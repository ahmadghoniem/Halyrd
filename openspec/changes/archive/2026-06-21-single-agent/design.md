## Context

The Spine (`paper-loop`, archived) shipped a fleet-shaped backend: `agent_id` on every table, REST nested under `/agents/current`, and a documented-but-unbuilt fleet surface (`POST/GET /agents`, `GET /agents/{id}`, `PATCH /agents/{id}/config`). Halyrd is single-agent; a real fleet is parked post-hackathon (D10). The `api` spec already named `/agents/current` canonical and deferred `/agents/{id}`, but the schema and docs never simplified. This change collapses the backend to an honest single-agent shape.

The OpenAPI contract (`apps/api/openapi.json` → `packages/api-types/src/schema.ts`) is frozen and consumed by the separate `halyrd-front` repo and the in-repo `dashboard` change (0/16, not started). Both are owned by the same author and re-point as part of this coordinated break.

## Goals / Non-Goals

**Goals:**
- Flat root REST surface (`/agent`, `/equity`, `/trades`, `/journal`, `/evaluation`, `/risk/*`, `/watchlist`, `/config/versions`) and `WS /ws`.
- Drop `agent_id` (column + FK) from the six dependent tables; `evaluation_state` becomes a singleton row.
- Keep `agents` as a one-row identity table (the seam Change #2a populates with ERC-8004 identity).
- Regenerate the frozen contract (`openapi.json` + `api-types`).
- Zero money-path behavior change; full `pytest` stays green.

**Non-Goals:**
- Building any real fleet behavior (D10) or `POST /agents`.
- Change #2a identity wiring or Change #2b live execution (`LiveExecutor`, kill switch, `lifecycle_events`). Promote/demote/kill paths are renamed in the `api` contract spec for coherence but remain unimplemented (still `PaperExecutor` only; `LiveExecutor` lands in #2b).
- Editing the `halyrd-front` repo or the `dashboard` change's specs/tasks.

## Decisions

- **Flat root paths over keeping the `/agents/current` prefix or a `/v1` namespace.** A single-agent product has one implicit subject; nesting it under a collection that has one member is the noise we're removing. Rejected: keeping `/agents/current` (leaves the fleet framing the user asked to drop); a `/v1` prefix (versioning is not a goal of this slice).
- **Retain `agents` as a singleton table; drop `agent_id` from the other six.** The agent's own identity row is the forward seam for #2a (ERC-8004 token id / profile uri attach here). The `agent_id` *foreign keys* on `config_versions`, `evaluation_state`, `trades`, `equity_snapshots`, `journal`, `risk_blocks` carry no information when there is one agent, so they go. Rejected: dropping `agents` entirely (forces #2a to re-introduce it within a slice or two).
- **`evaluation_state` singleton key.** Its primary key was `agent_id`; replace with a constant single-row key (`id INTEGER PRIMARY KEY CHECK (id = 1)`), and have the store always read/write the `id = 1` row. Rejected: a keyless one-row table (no upsert target).
- **No data migration — rewrite `CREATE TABLE` statements and reseed.** The dev DB (`apps/api/halyrd.db`) is ephemeral and reseeded on boot; tests use a fresh `tmp_path` DB. There is no production data, so an `ALTER`-based migration is unwarranted; the migration list ships the new table shapes and a stale local DB is deleted (documented in tasks).
- **`agents.id` stays the constant `"halyrd-seed"`.** `GET /agent` still returns an `id` (consumed by the FE as the agent's stable handle); keeping the seeded constant avoids a gratuitous identifier churn. `get_agent_id()` / `SEED_AGENT_ID` threading through call sites is removed — the store methods no longer take an `agent_id` argument; seeding still writes the one `agents` row.
- **Contract regen via the existing pipeline.** Export `app.openapi()` to `apps/api/openapi.json` (FastAPI, 2-space indent), then `pnpm --filter @repo/api-types generate` (`openapi-typescript`). No new tooling.

## Risks / Trade-offs

- **[Breaks the frozen OpenAPI contract]** → Downstream `halyrd-front` + the `dashboard` change must re-point to flat paths. Mitigation: `dashboard` is unstarted (0/16) so no rework lands; `halyrd-front` is owned by the same author; `api-types` is regenerated in the same change so the typed bridge updates atomically.
- **[Stale local `halyrd.db` with the old schema]** → `CREATE TABLE IF NOT EXISTS` will not migrate an existing dev DB, causing column-mismatch errors at runtime. Mitigation: delete `apps/api/halyrd.db` as a task step (it is gitignored and ephemeral); CI/tests are unaffected (fresh `tmp_path`).
- **[`api` spec touches deferred action endpoints]** → Renaming `POST /promote` / `/kill-switch` in the contract spec edges near #2b. Mitigation: spec-text only, no implementation; keeps the locked surface internally consistent (all-flat) so #2b inherits the right shape.

## Migration Plan

1. Land schema + store + loop + route changes; update tests to flat paths / no `agent_id`.
2. Delete the local `apps/api/halyrd.db`; reseed happens on next boot.
3. Export `openapi.json`; run `api-types` codegen; commit both.
4. Update docs (AGENTS.md, Architecture §4, API & DSL §2/§4, ROADMAP).
5. Coordinate `halyrd-front` re-point (out of this change's tree). Rollback = revert the change commit and re-run codegen against the prior `openapi.json`.

## Open Questions

- None blocking. (Promote/demote/kill stay unimplemented until #2b; their flat paths are reserved in the contract spec now.)
