## Context

Halyrd's `agents` table is a single-row singleton (`id = "halyrd-seed"`) carrying status/phase/market_mode/last_heartbeat/active_config_version_id (post-`single-agent`, flat `/agent` surface). The Architecture doc (§3.10) and Tech Stack (§5) name `bnbagent` — a Python SDK for ERC-8004 identity + x402 — as the mechanism: register the agent's on-chain identity on **BSC testnet**, gas-free via the MegaFuel paymaster. The API & DSL Reference (§4) reserves `GET /agents/current/identity → { erc8004_token_id, profile_uri, bscscan_url }` for Change #2a; under the flattened post-`single-agent` surface this becomes `GET /agent/identity`. This change depends on `single-agent` having landed (the `agents` singleton + flat `/agent` route must exist first); it does not modify any `single-agent` artifact.

Identity sits deliberately **off the money path** — the same posture as the LLM (D6): it produces an auditable, identifiable agent profile, but registering, re-registering, or failing to register must never gate, delay, or alter a trade. The scheduler loop (Architecture §3.7) has no identity step.

## Goals / Non-Goals

**Goals:**
- A registration path that calls the `bnbagent` SDK to register the single seeded agent's ERC-8004 identity on BSC testnet and persists `erc8004_token_id` + `profile_uri` on the `agents` singleton row.
- `GET /agent/identity` returning `erc8004_token_id`, `profile_uri`, a derived BscScan URL, and a track-record URL, with an explicit "unregistered" state (no token id yet) before registration has run.
- Registration/identity failures (SDK error, RPC unavailable, missing key) are caught, journaled-equivalent (logged), and never raise into or block the trading loop.
- Deterministic, fully offline tests: the `bnbagent` SDK and any chain RPC call are mocked; no real network/chain calls in the test suite.
- Secrets (BSC testnet RPC URL, signer private key) live only in `apps/api/.env`, never committed.

**Non-Goals:**
- Live execution / TWAK wiring (Change #2b) — identity registration is independent of, and does not gate, the promote/demote/live path.
- Multi-agent fleet, per-agent wallet/identity isolation, or multiple identities (D10, post-hackathon) — exactly one `agents` row, exactly one identity.
- Building or wiring the actual `bnbagent` SDK call, FastAPI route, or migration in code — this change is a proposal only; implementation is a future change/task slice that consumes this spec.
- Re-registration / identity rotation flows — out of scope for the hackathon build.

## Decisions

- **New external dependency: `bnbagent` Python SDK (ERC-8004 + BSC testnet, gas-free via MegaFuel paymaster).** This is the only SDK named in the Architecture/Tech Stack docs for identity and is required to claim the "Best Use of BNB AI Agent SDK" prize angle. Rejected: hand-rolling ERC-8004 registration calls directly against a BSC RPC — more surface area, no paymaster integration, and forfeits the prize angle the SDK choice was made for (D17).
- **Identity columns are an ADDED requirement on `agents`, not a MODIFIED rewrite of `single-agent`'s persistence requirement.** `single-agent`'s `agent-core` delta already names the `agents` singleton as "the seam for Change #2a." Adding `erc8004_token_id` and `profile_uri` columns (nullable, additive `ALTER TABLE` / new `CREATE TABLE IF NOT EXISTS` shape) keeps this change purely additive and avoids a merge clash with `single-agent`'s in-flight delta. Rejected: modifying `agent-core`'s "SQLite persistence" requirement directly — risks conflicting edits if `single-agent` is still being applied.
- **One-shot registration, not a background poller.** Registration is triggered explicitly (a script or an admin-only action), not run automatically on every boot or every scheduler tick. This matches "off the money path" and avoids retry storms against a testnet RPC. Rejected: registering on every app startup — wasteful, and turns a one-shot identity event into a recurring chain call near the loop's lifecycle.
- **Mock the SDK boundary, not the HTTP layer, for tests.** Tests substitute a fake/mock `bnbagent` client (or the thin wrapper module that calls it) so `GET /agent/identity` and the registration path are exercised end-to-end without any real RPC or testnet call. Rejected: VCR-style HTTP cassettes against a live testnet — non-deterministic (testnet state drifts) and violates the offline-test invariant.
- **`bscscan` and track-record URLs are derived, not stored.** Only `erc8004_token_id` and `profile_uri` are persisted; the BscScan URL is computed from the token id (+ a configured contract address / chain id) and the track-record URL is computed from the existing dashboard base URL. Rejected: persisting computed URLs — redundant state that can drift from its inputs.
- **Unregistered state is a normal, non-error response.** `GET /agent/identity` returns 200 with `erc8004_token_id: null` / `profile_uri: null` (and no derived URLs) when registration has not run, rather than 404. Rejected: 404 — identity is a property of the single agent that always exists conceptually, just not yet populated; a 404 would force the dashboard to special-case "not found" vs "not yet registered."

## Risks / Trade-offs

- **[New external dependency: `bnbagent` SDK]** → adds a Python package with chain/network responsibilities to the backend. Mitigation: the SDK is invoked only from an isolated module (thin wrapper), never from the scheduler loop; all call sites are mocked in tests; failures are caught and logged, never propagated to trading code.
- **[BSC testnet flakiness / MegaFuel paymaster availability]** → registration could fail or hang against a real testnet at demo time. Mitigation: registration is a one-shot, out-of-band action (not on the request/trading path); `GET /agent/identity` always serves from the persisted row, so a registration failure leaves the endpoint in the well-defined "unregistered" state rather than failing requests.
- **[Secrets handling]** → a BSC signer key is new secret material. Mitigation: lives only in `apps/api/.env` (gitignored, per AGENTS.md); no key material in code, specs, or logs.
- **[Schema drift with `single-agent`]** → both changes touch the `agents` table. Mitigation: this change's persistence requirement is strictly additive (new nullable columns only); it does not restate or modify `single-agent`'s "SQLite persistence" requirement text, avoiding an archive-time merge conflict.

## Migration Plan

(Informational — no implementation in this change.) A future implementation change would: 1) land an additive migration adding `erc8004_token_id` / `profile_uri` (nullable) to `agents`; 2) add the `bnbagent`-wrapping module and a one-shot registration entrypoint; 3) add `GET /agent/identity`; 4) regenerate `openapi.json` + `packages/api-types`; 5) document the new `apps/api/.env` keys (RPC URL, signer key) without committing values. Rollback: the columns are additive and nullable, so reverting the route/module is non-destructive to existing data.

## Open Questions

- Exact BscScan URL template (testnet subdomain + contract address) — to be confirmed against the deployed ERC-8004 registry contract address at implementation time; not blocking for this proposal.
- Whether registration is triggered by a CLI script, an admin HTTP action, or both — left to the implementing change's tasks.md; this proposal only requires that registration is off the scheduler loop.
