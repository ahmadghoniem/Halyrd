"""Quote verification guards and exceptions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from halyrd_api.models import VerifiedQuote


class QuoteDivergence(Exception):
    """Verified price diverged too far from reference mid."""

    def __init__(self, pair: str, mid: float, verified: float, divergence_bps: float) -> None:
        self.pair = pair
        self.mid = mid
        self.verified = verified
        self.divergence_bps = divergence_bps
        super().__init__(
            f"{pair}: divergence {divergence_bps:.2f} bps (mid {mid}, verified {verified})"
        )


class QuoteStale(Exception):
    """Quote/block age exceeded freshness threshold."""

    def __init__(self, pair: str, block_age_s: float, max_age_s: float) -> None:
        self.pair = pair
        self.block_age_s = block_age_s
        self.max_age_s = max_age_s
        super().__init__(f"{pair}: quote stale ({block_age_s:.1f}s > {max_age_s:.1f}s)")


class InsufficientLiquidity(Exception):
    """Quote revert or impact blowout."""

    def __init__(self, pair: str, reason: str) -> None:
        self.pair = pair
        self.reason = reason
        super().__init__(f"{pair}: insufficient liquidity — {reason}")


@dataclass(frozen=True)
class QuoteVerifierConfig:
    max_quote_divergence_bps: float = 75.0
    max_block_age_s: float = 12.0
    slippage_bps: float = 50.0
    min_edge_cost_multiple: float = 3.0


def apply_slippage(exec_price: float, side: Literal["buy", "sell"], slippage_bps: float) -> float:
    """Make the fill price worse by slippage_bps."""
    factor = 1 + slippage_bps / 10_000
    if side == "buy":
        return exec_price * factor
    return exec_price / factor


def check_quote(
    quote: VerifiedQuote,
    mid: float,
    config: QuoteVerifierConfig,
) -> VerifiedQuote:
    """Run divergence and staleness guards on a quote.

    Raises QuoteDivergence, QuoteStale, or InsufficientLiquidity.
    """
    if quote.block_age_s > config.max_block_age_s:
        raise QuoteStale(quote.pair, quote.block_age_s, config.max_block_age_s)

    divergence_bps = abs(quote.exec_price - mid) / mid * 10_000
    if divergence_bps > config.max_quote_divergence_bps:
        raise QuoteDivergence(quote.pair, mid, quote.exec_price, divergence_bps)

    if quote.price_impact_bps > 500:  # placeholder liquidity guard
        raise InsufficientLiquidity(quote.pair, f"impact {quote.price_impact_bps:.0f} bps")

    return quote
