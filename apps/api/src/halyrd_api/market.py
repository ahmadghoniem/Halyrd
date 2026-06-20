"""Deterministic replay feed implementing the QuoteVerifier seam."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from halyrd_api.models import VerifiedQuote
from halyrd_api.quotes import (
    QuoteDivergence,
    QuoteVerifierConfig,
    check_quote,
)


@dataclass
class ReplaySeries:
    """Per-symbol deterministic price + cost series."""

    prices: list[float]
    fee_bps: list[float] | None = None
    gas_usd: list[float] | None = None
    block_age_s: list[float] | None = None
    impact_bps: list[float] | None = None
    divergence_bps: list[float] | None = None  # exec_price vs mid, before slippage

    def _get(self, series: list[float] | None, tick: int, default: float) -> float:
        if series is None:
            return default
        return series[tick % len(series)]

    def snapshot(
        self,
        tick: int,
        default_fee_bps: float = 25.0,
        default_gas_usd: float = 0.5,
    ) -> dict[str, float]:
        return {
            "price": self.prices[tick % len(self.prices)],
            "fee_bps": self._get(self.fee_bps, tick, default_fee_bps),
            "gas_usd": self._get(self.gas_usd, tick, default_gas_usd),
            "block_age_s": self._get(self.block_age_s, tick, 1.0),
            "impact_bps": self._get(self.impact_bps, tick, 10.0),
            "divergence_bps": self._get(self.divergence_bps, tick, 0.0),
        }


class ReplayFeed:
    """Offline deterministic quote source for the Spine."""

    def __init__(
        self,
        series: dict[str, ReplaySeries],
        config: QuoteVerifierConfig | None = None,
        base_symbol: str = "USDT",
    ) -> None:
        self.series = series
        self.config = config or QuoteVerifierConfig()
        self.base_symbol = base_symbol
        self.tick = 0

    def advance(self) -> None:
        self.tick += 1

    def current_mid(self, symbol: str) -> float:
        if symbol == self.base_symbol:
            return 1.0
        return self.series[symbol].snapshot(self.tick)["price"]

    def verify(
        self, pair: str, side: Literal["buy", "sell"], amount_in: float
    ) -> VerifiedQuote:
        symbol = pair.split("/")[0]
        if symbol not in self.series:
            raise QuoteDivergence(pair, 0.0, 0.0, float("inf"))

        snap = self.series[symbol].snapshot(self.tick)
        mid = snap["price"]

        # The verifier's exec_price may diverge from mid (impact/latency).
        # Executor slippage is applied later in PaperExecutor.
        exec_price = mid * (1 + snap["divergence_bps"] / 10_000)
        # exec_price is quote-asset (USDT) per base-asset (token).
        amount_out = amount_in / exec_price if side == "buy" else amount_in * exec_price

        quote = VerifiedQuote(
            pair=pair,
            side=side,
            amount_in=amount_in,
            amount_out=amount_out,
            exec_price=exec_price,
            price_impact_bps=snap["impact_bps"],
            fee_bps=snap["fee_bps"],
            gas_usd=snap["gas_usd"],
            block_age_s=snap["block_age_s"],
            block_number=self.tick,
            source="replay",
        )
        return check_quote(quote, mid, self.config)
