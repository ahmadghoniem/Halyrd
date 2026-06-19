from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Halyrd API", version="0.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/agents/current")
async def get_current_agent() -> dict[str, str]:
    return {
        "id": "seed",
        "name": "Halyrd",
        "status": "PAPER",
        "phase": "paper",
        "market_mode": "spot",
    }
