---
name: monorepo-conventions
description: Scaffolding and conventions for the Halyrd polyglot monorepo (Turborepo + pnpm for the JS graph, uv for the Python backend). Use when creating the repo, adding an app or package, wiring turbo.json, or reviewing structure against best practices.
---

# Halyrd monorepo conventions

Distilled from the Turborepo best-practices skill, scoped to Halyrd's actual shape: a **polyglot** monorepo where Turborepo/pnpm own the JS/TS graph and the Python backend (`apps/api`) runs on its own toolchain (`uv`). Turborepo is JS/TS-only — it **runs** Python tasks but does **not** cache them; the top-level `justfile` is the cross-language entry point.

See [[Halyrd — Architecture]] "Start here → Repo & build" for the canonical tree this skill scaffolds.

## Target tree

```
apps/dashboard        TanStack dashboard — product UI, runs locally with the agent
apps/api              Python · FastAPI + asyncio (agent loop, risk engine, executors, x402,
                        StrategySpec DSL + compiler + validator)
apps/www              Astro marketing site — halyrd.xyz (landing + /roadmap + /releases). Stub.
apps/docs             Astro Starlight — docs.halyrd.xyz. Stub.
packages/api-types    OpenAPI-generated TS bridge (D17)
packages/ui           shared design system: CSS tokens (all apps) + React components (dashboard) (@repo/ui)
packages/typescript-config   shared base.json / nextjs.json / library.json (@repo/typescript-config)
packages/eslint-config       shared base / next / library configs (@repo/eslint-config)
skill/                Track 2 CMC Skill submission bundle (validate_spec.py packaged from apps/api)
openspec/             change proposals + specs
justfile              cross-language orchestrator: uv (api) + turbo (JS apps/packages)
pnpm-workspace.yaml   packages: ["apps/*", "packages/*"]
turbo.json            pipeline (see below)
pnpm-lock.yaml        REQUIRED — reproducible builds + correct cache keys
```

Astro caveat: `apps/www` and `apps/docs` are Astro (not React) — they share only `@repo/ui` **design tokens** (CSS), never React components. Per-route apps (`apps/roadmap`, etc.) are an anti-pattern: `/roadmap`, `/releases` are routes inside `apps/www`.

## Hard rules (carry these into OpenSpec / build time)

1. **Root `package.json` only delegates.** Scripts are `turbo run <task>` and nothing else; `private: true`; pin `packageManager`; devDependencies limited to repo tooling (`turbo`), never app deps like `react`/`next`.
2. **Package tasks, not root tasks.** Every app/package owns its own `build`/`lint`/`test`/`typecheck`. Root tasks are a last resort (they serialize, can't be filtered or cached individually).
3. **No root `.env`** — anti-pattern. Each app owns its env: `apps/api/.env` (TWAK keys, RPC URLs, wallet), `apps/dashboard/.env`. Scopes secrets to the app that needs them; avoids coarse cache invalidation and all-packages-get-all-vars coupling.
4. **No root `tsconfig.json`.** Each package extends from `@repo/typescript-config`. Same pattern for ESLint via `@repo/eslint-config`.
5. **`@repo/*` namespacing** for every internal package; import across packages by package name (`@repo/ui/button`), never by relative path into another package's internals.
6. **Shared code → a package.** Anything used by more than one app moves to `packages/`, never left inside an app's folder.
7. **`turbo run`, never bare `turbo`** in package.json/CI. Avoid `&&`-chaining turbo tasks and `--parallel`; express ordering with `dependsOn` instead.
8. **Outputs declared for every file-producing task** (e.g. `dist/**`, `.next/**` minus cache). Hash env vars explicitly via `env`; use `globalPassThroughEnv` for CI vars (`GITHUB_TOKEN`).
9. **Per-package `turbo.json` with `extends: ["//"]`** instead of cluttering root with `pkg#task` overrides. Use `$TURBO_ROOT$` not `../` in `inputs`.

## Polyglot caveat — `apps/api` (Python)

Turborepo can't cache Python. Two options:

- **(Recommended) Thin `package.json` in `apps/api`** whose `dev`/`lint`/`test` scripts shell out to `uv`, so one `turbo run dev` boots web + api together. Turbo *runs* it, does not *cache* it — that's fine (Python isn't a compiled build artifact).
- Or keep Python fully outside turbo and start it only via the `justfile`.

Either way the `justfile` is the real cross-language root command (`just dev`, `just test`) — this is not the "root task" anti-pattern, which is specifically about JS tasks bypassing turbo.

## Root `turbo.json` starting point

```json
{
  "$schema": "https://turbo.build/schema.json",
  "tasks": {
    "build": { "dependsOn": ["^build"], "outputs": ["dist/**", ".next/**", "!.next/cache/**"] },
    "lint": {},
    "test": { "dependsOn": ["build"] },
    "dev":  { "cache": false, "persistent": true }
  }
}
```

## Provenance

Derived from the Turborepo best-practices skill (`SKILL.md` + `references/best-practices/structure.md`). This file is the Halyrd-specific distillation — keep it in sync with the Architecture doc's "Repo & build" block if either changes.
