## Why

Halyrd's pitch is an auditable, self-custodial agent with a verifiable track record. Today the agent has no on-chain identity — there is nothing a judge or counterparty can resolve to confirm "this is the agent that produced this track record." The BNB AI Agent SDK (`bnbagent`) makes ERC-8004 registration on BSC testnet gas-free (MegaFuel paymaster), and it is one of the two prizes the Python backend choice (D17) was made for. Registering now, ahead of live execution (#2b), lets the identity card and profile URI exist for the rest of the hackathon build and demo. This change depends on `single-agent` (flat `/agent` surface, `agents` singleton row) having landed first — it populates the seam that change deliberately left for ERC-8004 identity.

## What Changes

- **New on-chain registration path**: a one-shot registration flow (via the `bnbagent` SDK) registers the single seeded agent's ERC-8004 identity on BSC testnet and stores the resulting `erc8004_token_id` + `profile_uri` on the `agents` singleton row.
- **New `GET /agent/identity` (flat path)**: returns `erc8004_token_id`, `profile_uri`, a derived BscScan URL, and a track-record URL; returns a clear "unregistered" state (no token id yet) when registration has not run.
- Identity is off the money path: registration is not part of the scheduler loop's per-cycle work, runs independently of trading, and any registration/identity failure (SDK error, RPC failure, missing keys) MUST NOT block, delay, or alter a paper trade.
- All `bnbagent` SDK / chain interaction is mocked in tests — no real network or chain calls in the test suite (deterministic, offline).

## Capabilities

### New Capabilities
- `identity`: ERC-8004 on-chain agent registration (via `bnbagent` SDK, BSC testnet) and the `GET /agent/identity` read endpoint, including the unregistered state.

### Modified Capabilities
<!-- none — this change is additive only; it does not modify single-agent's API or agent-core delta requirements -->

## Impact

- **Code (future implementation, not built in this change):** `apps/api/src/halyrd_api/` — a new `identity.py` (or similar) module wrapping the `bnbagent` SDK; `store.py` gains identity columns + accessors on the `agents` singleton (additive migration, no change to existing columns); `api.py` gains the `GET /agent/identity` route; `.env` gains BSC testnet RPC + signer key entries (never committed).
- **Contract:** `apps/api/openapi.json` + `packages/api-types/src/schema.ts` regenerated to add the new path once implemented.
- **Dependency:** built against the post-`single-agent` flat surface (`/agent`, `agents` singleton with `id = "halyrd-seed"`). Assumes `single-agent` has merged before implementation starts.
- **New external dependency:** `bnbagent` Python SDK (ERC-8004 + BSC testnet). See `design.md` for the offline/mock testing strategy and risks.

## Out of Scope

- Live execution / TWAK wiring (Change #2b).
- Multi-agent fleet, per-agent wallet isolation, multiple on-chain identities (D10, post-hackathon).
- Editing `single-agent`'s change artifacts or `apps/api` implementation code (this is a proposal-only change).
