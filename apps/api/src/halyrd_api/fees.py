"""Fee filter — expected edge must clear costs by a multiple."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from halyrd_api.models import Signal, VerifiedQuote


@dataclass(frozen=True)
class FeeFilter:
    min_edge_cost_multiple: float = 3.0
    slippage_bps: float = 50.0

    def check(
        self,
        signal: Signal,
        quote: VerifiedQuote,
        side: Literal["buy", "sell"],
        amount_in: float,
    ) -> bool:
        """Return True iff expected edge exceeds N× total cost.

        total_cost = swap fee + gas + pessimistic slippage.
        """
        # Notional in USD terms.
        if side == "buy":
            notional = amount_in
        else:
            notional = amount_in * quote.exec_price

        fee_usd = notional * quote.fee_bps / 10_000
        slippage_usd = notional * self.slippage_bps / 10_000
        total_cost = fee_usd + quote.gas_usd + slippage_usd

        return signal.expected_edge_usd > self.min_edge_cost_multiple * total_cost
