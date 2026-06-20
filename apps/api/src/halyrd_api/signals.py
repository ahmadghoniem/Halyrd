"""SignalEngine protocol + deterministic stub."""

from __future__ import annotations

import random

from halyrd_api.models import MarketSnapshot, Signal


class RandomSignalEngine:
    """Deterministic stub satisfying SignalEngine. Never emits SHORT on spot."""

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self.tick = 0
        self._sides = ["BUY", "SELL", "HOLD", "STAND_ASIDE"]

    def _rng(self, symbol: str) -> random.Random:
        # Combine seed, symbol, and tick for stable-but-varied per-asset outputs.
        return random.Random(f"{self.seed}:{symbol}:{self.tick}")

    def generate(self, market: MarketSnapshot) -> Signal:
        rng = self._rng(market.symbol)
        side = rng.choice(self._sides)
        expected_edge_usd = rng.uniform(0.2, 5.0)
        return Signal(
            symbol=market.symbol,
            side=side,  # type: ignore[arg-type]
            expected_edge_usd=round(expected_edge_usd, 4),
            reason="random stub signal",
        )

    def should_exit(
        self, symbol: str, entry_price: float, market: MarketSnapshot
    ) -> tuple[bool, str]:
        rng = self._rng(symbol)
        # 30% chance to exit on any tick; deterministic for the same inputs.
        return (rng.random() < 0.3, "random stub exit")

    def advance(self) -> None:
        self.tick += 1


class ConstantSignalEngine:
    """Test helper: always returns the same signal."""

    def __init__(
        self,
        side: str,
        expected_edge_usd: float = 5.0,
        exit_after: int | None = None,
    ) -> None:
        self.side = side
        self.expected_edge_usd = expected_edge_usd
        self.exit_after = exit_after
        self.tick = 0

    def generate(self, market: MarketSnapshot) -> Signal:
        return Signal(
            symbol=market.symbol,
            side=self.side,  # type: ignore[arg-type]
            expected_edge_usd=self.expected_edge_usd,
            reason="constant test signal",
        )

    def should_exit(
        self, symbol: str, entry_price: float, market: MarketSnapshot
    ) -> tuple[bool, str]:
        self.tick += 1
        if self.exit_after is not None and self.tick >= self.exit_after:
            return (True, "test exit")
        return (False, "")

    def advance(self) -> None:
        pass
