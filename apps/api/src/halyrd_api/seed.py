"""Seeding logic for the single hackathon agent."""

from __future__ import annotations

from datetime import UTC, datetime

from halyrd_api.models import EvaluationConfig, Watchlist, WatchlistEntry
from halyrd_api.store import Store

SEED_AGENT_ID = "halyrd-seed"


async def seed_agent(
    store: Store,
    agent_id: str = SEED_AGENT_ID,
    name: str = "Halyrd",
    starting_balance: float = 10_000.0,
    watchlist: Watchlist | None = None,
) -> str:
    """Create the seeded agent, its root config version, and evaluation state.

    Returns the active config_version_id.
    """
    await store.create_agent(
        agent_id=agent_id,
        name=name,
        status="active",
        phase="paper",
        market_mode="spot",
    )

    evaluation_config = EvaluationConfig(
        market_mode="spot",
        preset="balanced",
        max_drawdown_pct=30.0,
        daily_drawdown_pct=8.0,
        max_consecutive_losses=4,
        eval_window_days=7,
        trade_floor=10,
        promotion_mode="manual",
    )

    if watchlist is None:
        watchlist = Watchlist(
            entries=[
                WatchlistEntry(symbol="CAKE", fee_bps=25.0),
                WatchlistEntry(symbol="BNB", fee_bps=25.0),
                WatchlistEntry(symbol="USDT", fee_bps=5.0),
                WatchlistEntry(symbol="BTCB", fee_bps=25.0),
            ]
        )

    config_version = await store.create_config_version(
        agent_id=agent_id,
        evaluation_config=evaluation_config,
        watchlist=watchlist,
        starting_balance=starting_balance,
        parent_id=None,
    )

    await store.set_active_config_version(agent_id, config_version.id)
    await store.ensure_evaluation_state(agent_id, window_start=datetime.now(UTC))

    return config_version.id
