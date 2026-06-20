"""Halyrd API — FastAPI app wiring + agent startup."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from halyrd_api.api import router as api_router
from halyrd_api.events import EventHub
from halyrd_api.execution import PaperExecutor
from halyrd_api.fees import FeeFilter
from halyrd_api.journal import JournalWriter
from halyrd_api.liquidity import FixtureLiquiditySource
from halyrd_api.loop import PaperLoop
from halyrd_api.market import ReplayFeed, ReplaySeries
from halyrd_api.models import Watchlist
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import QuoteVerifierConfig
from halyrd_api.risk import RiskEngine
from halyrd_api.seed import seed_agent
from halyrd_api.signals import RandomSignalEngine
from halyrd_api.store import Store
from halyrd_api.ws import router as ws_router

SCHEDULE_INTERVAL_SECONDS = 60  # 1-minute ticks for headless demo; production: 15-30 min


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    store = Store()
    await store.connect()
    await store.migrate()

    # Seed the single agent if not present.
    agent = await store.get_agent("halyrd-seed")
    if agent is None:
        ranking = await FixtureLiquiditySource().rank()
        watchlist = Watchlist(entries=ranking[:4])
        await seed_agent(store, watchlist=watchlist, starting_balance=10_000.0)

    agent = await store.get_agent("halyrd-seed")
    if agent is None or agent.active_config_version_id is None:
        raise RuntimeError("Failed to seed agent")
    config = await store.get_config_version(agent.active_config_version_id)
    if config is None:
        raise RuntimeError("Active config version missing")
    eval_state = await store.ensure_evaluation_state("halyrd-seed")

    # Build deterministic replay feed for the active watchlist.
    feed = ReplayFeed(
        {
            entry.symbol: ReplaySeries(prices=[1.0 + i * 0.1])
            for i, entry in enumerate(config.watchlist.entries)
        },
        QuoteVerifierConfig(),
    )
    portfolio = Portfolio.from_cash(config.starting_balance)
    executor = PaperExecutor(feed, portfolio)
    events = EventHub()
    loop = PaperLoop(
        store=store,
        agent_id="halyrd-seed",
        config_version_id=config.id,
        watchlist=config.watchlist,
        starting_balance=config.starting_balance,
        signal_engine=RandomSignalEngine(seed=42),
        feed=feed,
        fee_filter=FeeFilter(),
        executor=executor,
        risk_engine=RiskEngine(config.evaluation_config),
        portfolio=portfolio,
        events=events,
        journal=JournalWriter(),
        eval_state=eval_state,
    )

    app.state.store = store
    app.state.events = events
    app.state.loop = loop

    # Start the headless scheduler in the background.
    task = asyncio.create_task(_scheduler(loop))

    yield

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    await store.close()


async def _scheduler(loop: PaperLoop) -> None:
    while True:
        await asyncio.sleep(SCHEDULE_INTERVAL_SECONDS)
        await loop.tick()


def create_app() -> FastAPI:
    app = FastAPI(title="Halyrd API", version="0.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    app.include_router(ws_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
