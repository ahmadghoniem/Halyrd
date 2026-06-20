"""Liquidity ranking for watchlist candidates — off the money path."""

from __future__ import annotations

from halyrd_api.models import WatchlistEntry

# A small deterministic stand-in for the competition allowlist + PancakeSwap ranking.
# In production (2b) this is replaced by an on-chain RPC ranker.
FIXTURE_RANKING: list[WatchlistEntry] = [
    WatchlistEntry(symbol="CAKE", fee_bps=25.0),
    WatchlistEntry(symbol="BNB", fee_bps=25.0),
    WatchlistEntry(symbol="BTCB", fee_bps=25.0),
    WatchlistEntry(symbol="ETH", fee_bps=25.0),
    WatchlistEntry(symbol="USDT", fee_bps=5.0),
    WatchlistEntry(symbol="XRP", fee_bps=30.0),
    WatchlistEntry(symbol="ADA", fee_bps=30.0),
]


class FixtureLiquiditySource:
    """Deterministic liquidity ranking for tests and offline Spine."""

    async def rank(self) -> list[WatchlistEntry]:
        return FIXTURE_RANKING.copy()
