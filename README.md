# Halyrd

Self-custodial AI trading agent — paper-trades live markets, graduates to real funds after proving risk discipline.

- **Track 1:** Live spot agent on BSC via TWAK (Jun 22–28)
- **Track 2:** CMC Strategy Skill (`skill/`)

## Monorepo layout

```
apps/dashboard        TanStack Start dashboard — the product UI, runs locally w/ the agent
apps/api              Python FastAPI + asyncio agent (backend)
apps/www              Astro marketing site — halyrd.xyz (landing + /roadmap + /releases). Stub.
apps/docs             Astro Starlight — docs.halyrd.xyz. Stub.
packages/api-types    OpenAPI-generated TS bridge
packages/ui           Shared design system: CSS tokens (all apps) + React components (dashboard)
packages/typescript-config, packages/eslint-config
skill/                Track 2 submission bundle
openspec/             Spec-driven change proposals
docs/                 Canonical design docs (from vault)
```

## Local dev

**Prerequisites:** Node 20.19+, pnpm, uv. Optional: `just` for cross-language commands.

```bash
pnpm install
cd apps/api && uv sync
pnpm dev          # turbo run dev — boots dashboard + api
```

Or without `just`:

```bash
pnpm dev
```

**Secrets:** No root `.env`. Use `apps/api/.env` (TWAK, RPC, wallet) and `apps/dashboard/.env` (API URLs). See `.env.example` in each app.

## OpenSpec

```bash
openspec list
openspec view
```

Workflow: `/opsx:propose` → `/opsx:apply` → `/opsx:archive`

Canonical design: `docs/Halyrd — Architecture.md`
