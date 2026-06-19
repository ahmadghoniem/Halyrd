# Halyrd API

Python FastAPI backend — agent loop, risk engine, executors, x402.

Local dev (via turbo or directly):

```bash
uv sync
uv run uvicorn halyrd_api.main:app --reload --port 8000
```

Secrets: copy `.env.example` → `.env` (never commit).
