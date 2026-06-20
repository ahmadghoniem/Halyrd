"""Executor protocol + PaperExecutor pessimistic fill model."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from halyrd_api.models import Balances, Fill, QuoteVerifier, VerifiedQuote
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import QuoteVerifierConfig, apply_slippage


class PaperExecutor:
    """Offline spot executor that fills on the verified quote + pessimistic costs."""

    market_mode: Literal["spot", "futures"] = "spot"

    def __init__(
        self,
        verifier: QuoteVerifier,
        portfolio: Portfolio,
        config: QuoteVerifierConfig | None = None,
    ) -> None:
        self.verifier = verifier
        self._portfolio = portfolio
        self.config = config or QuoteVerifierConfig()

    def quote(self, pair: str, side: Literal["buy", "sell"], amount: float) -> VerifiedQuote:
        return self.verifier.verify(pair, side, amount)

    def execute(self, order: dict[str, Any], quote: VerifiedQuote | None = None) -> Fill:
        """Fill an order on a verified quote.

        Order shape:
          - buy:  ``{"symbol", "side": "buy", "notional_usd"}`` — USD to deploy.
          - sell: ``{"symbol", "side": "sell", "size"}`` — base-token quantity.

        ``Fill.size`` is always the base-token quantity, matching the portfolio's
        position convention. An already-verified ``quote`` may be passed to avoid a
        second verification on the same decision.
        """
        symbol = order["symbol"]
        side: Literal["buy", "sell"] = order["side"]

        if side not in {"buy", "sell"}:
            raise ValueError("SHORT is not supported in spot mode")

        pair = f"{symbol}/USDT"

        if side == "buy":
            notional_usd: float = float(order["notional_usd"])
            if quote is None:
                quote = self.verifier.verify(pair, side, notional_usd)
            fill_price = apply_slippage(quote.exec_price, side, self.config.slippage_bps)
            size = notional_usd / fill_price  # base-token quantity received
        else:
            size = float(order["size"])  # base-token quantity to sell
            if quote is None:
                quote = self.verifier.verify(pair, side, size)
            fill_price = apply_slippage(quote.exec_price, side, self.config.slippage_bps)

        notional = size * fill_price
        fee_usd = notional * quote.fee_bps / 10_000
        fill_cost = fee_usd + quote.gas_usd

        return Fill(
            symbol=symbol,
            side=side,
            size=size,
            fill_price=fill_price,
            fill_cost=fill_cost,
            fees=fee_usd,
            gas_usd=quote.gas_usd,
            ts=datetime.now(UTC),
            phase="paper",
        )

    def portfolio(self) -> Balances:
        return self._portfolio.balances
