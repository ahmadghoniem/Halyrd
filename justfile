# Cross-language orchestrator — coordinates uv (api) + turbo (web/packages).
# Not a "root task" anti-pattern: turbo owns JS; just coordinates two toolchains.

dev:
    turbo run dev

test:
    turbo run test
    cd apps/api && uv run pytest

api-dev:
    cd apps/api && uv run uvicorn halyrd_api.main:app --reload --host 127.0.0.1 --port 8000

dashboard-dev:
    cd apps/dashboard && pnpm dev

lint:
    turbo run lint

typecheck:
    turbo run typecheck
