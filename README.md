# Halyrd

**Self-custodial AI trading agent.** It paper-trades live crypto markets under a strict risk policy, proves its discipline on a real track record, then graduates to trading real funds on BSC — keys never leaving your machine.

Built for the **BNB Hack: AI Trading Agent Edition** (CoinMarketCap × Trust Wallet × BNB Chain).

- **Track 1** — live spot agent on BSC via Trust Wallet Agent Kit (TWAK), live window **Jun 22–28**.
- **Track 2** — CMC Strategy Skill (`skill/`), due **Jun 21**.

## How it works

The core is a **policy layer proven end to end** before any real money moves:

```
                  ┌──────────────── apps/api (Python) ────────────────┐
  market data  →  pull → signal → verify quote → fee filter → RISK → execute/skip → snapshot → journal
                  │      (SignalEngine)        (honest quote)  (veto)   (PaperExecutor)                │
                  └───────────────────────────────────┬───────────────────────────────────┘
                                          FastAPI REST + WebSocket
                                                       │  OpenAPI → packages/api-types
                                          apps/dashboard (TanStack Start)
                                   equity curve · journal · KPI strip · PAPER badge
```

Key principles:
- **Honest paper fills.** Fills come from a *verified executable quote* (TWAK `--quote-only`) with pessimistic slippage + real fee + gas — never a flattering mid price. A paper track record built this way carries over to live trading without surprises.
- **The Risk Engine is the product.** A pre-trade policy layer vetoes orders that would breach drawdown / streak limits, emitting a `risk_veto` you can see in the journal and over WebSocket. This is the thing the agent earns trust with.
- **LLM off the money path.** Every money-touching decision is deterministic code; the LLM only writes journal prose.
- **Strategy is pluggable and deferred.** The whole backend is built against a `SignalEngine` interface with a stub, so nothing waits on a profitable strategy (the real one drops in later).

## Monorepo layout

```
apps/api          Python · FastAPI + asyncio + SQLite agent loop (uv)
apps/dashboard    TanStack Start dashboard — the product UI, runs locally with the agent
apps/www          Astro marketing site — halyrd.xyz (landing + /roadmap + /releases). Stub.
apps/docs         Astro Starlight — docs.halyrd.xyz. Stub.
packages/api-types          OpenAPI-generated TS bridge (no runtime type-sharing)
packages/ui                 shared design system: CSS tokens (all apps) + React components (dashboard)
packages/typescript-config, packages/eslint-config   shared base configs (@repo/*)
skill/            Track 2 CMC Strategy Skill submission bundle
openspec/         spec-driven change proposals + the locked api/metrics contract
docs/             canonical design docs + ROADMAP + generated artifacts
```

**Stack:** Turborepo + pnpm own the JS/TS graph; the Python backend (`apps/api`) runs on `uv`; a top-level `justfile` is the cross-language entry point. See `skills/monorepo-conventions/SKILL.md`.

## Local dev

**Prerequisites:** Node 20.19+, pnpm, uv. Optional: `just` for one-command cross-language boot.

```bash
pnpm install                 # JS workspace
cd apps/api && uv sync       # Python backend
cd ../.. && just dev         # boots api + dashboard together  (or: pnpm dev)
```

Backend only: `just api-dev` · Dashboard only: `just dashboard-dev` · Tests: `just test`.

**Secrets:** no root `.env`. Each app owns its env — `apps/api/.env` (TWAK, RPC, wallet) and `apps/dashboard/.env` (API URLs). See `.env.example` in each app.

## Spec-driven development (OpenSpec)

Work is planned as **one change per vertical slice** (D22). Each change holds a proposal, design, tasks, and delta specs; acceptance = named tests green.

```bash
openspec list                # active changes
openspec view                # browse
openspec validate <change> --strict
```

In Claude Code or Cursor, drive it with `/opsx:propose` → `/opsx:apply` → `/opsx:archive`.

**Current changes**
- `paper-loop` — the backend spine (headless agent → API/WS → real `risk_veto`). Implements a subset of the locked `api`/`metrics` contract and freezes `packages/api-types`.
- `dashboard` — the `/` UI, built in parallel against that frozen contract.

## Docs

- `docs/Halyrd — Architecture.md` — components, decisions (D1–D22), build order.
- `docs/API & DSL Reference.md` — quote/fill model, data model, API surface (🔵 build-now / 🟡 roadmap tiers).
- `docs/Halyrd — Frontend.md` — screens, flows, UX.
- `docs/Track 2 — CMC Strategy Skill.md` — Track 2 deliverable.
- `docs/ROADMAP.md` — everything intentionally deferred, by future change.
- `docs/artifacts/paper-loop-spec-review.html` — pre-delegation spec review.

## Status

Planning + scaffold complete. `paper-loop` specs are validated and ready for implementation; `dashboard` follows on the frozen contract. No live trading until the agent proves risk discipline on paper.
