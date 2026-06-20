"""Price-aware virtual spot portfolio."""

from __future__ import annotations

from dataclasses import dataclass, field

from halyrd_api.models import Balances, Fill


@dataclass
class Portfolio:
    """Tracks cash, open positions, cost basis, and peak equity for drawdown."""

    balances: Balances
    peak_equity: float = field(init=False)
    entry_prices: dict[str, float] = field(default_factory=dict)
    entry_costs: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.peak_equity = self.balances.cash

    @classmethod
    def from_cash(cls, cash: float) -> Portfolio:
        return cls(Balances(cash=cash))

    def equity(self, prices: dict[str, float]) -> float:
        eq = self.balances.equity(prices)
        if eq > self.peak_equity:
            self.peak_equity = eq
        return eq

    def dd_from_peak(self, prices: dict[str, float]) -> float:
        eq = self.equity(prices)
        if self.peak_equity <= 0:
            return 0.0
        return (eq - self.peak_equity) / self.peak_equity * 100.0

    def open_position(self) -> str | None:
        for symbol, qty in self.balances.positions.items():
            if qty > 0:
                return symbol
        return None

    def has_position(self, symbol: str) -> bool:
        return self.balances.positions.get(symbol, 0.0) > 0

    def apply_fill(self, fill: Fill) -> float:
        """Apply a fill and return realized PnL (0 for opening buys)."""
        symbol = fill.symbol
        size = fill.size
        notional = size * fill.fill_price
        cost = fill.fill_cost
        realized_pnl = 0.0

        if fill.side == "buy":
            self.balances.cash -= notional + cost
            old_size = self.balances.positions.get(symbol, 0.0)
            new_size = old_size + size
            self.entry_prices[symbol] = (
                (self.entry_prices.get(symbol, 0.0) * old_size + fill.fill_price * size) / new_size
                if new_size > 0
                else fill.fill_price
            )
            self.entry_costs[symbol] = self.entry_costs.get(symbol, 0.0) + cost
            self.balances.positions[symbol] = new_size
        elif fill.side == "sell":
            entry_price = self.entry_prices.get(symbol, fill.fill_price)
            entry_cost = self.entry_costs.get(symbol, 0.0)
            realized_pnl = (fill.fill_price - entry_price) * size - entry_cost - cost
            self.balances.cash += notional - cost
            self.balances.positions[symbol] = self.balances.positions.get(symbol, 0.0) - size
            if self.balances.positions.get(symbol, 0.0) <= 0:
                del self.balances.positions[symbol]
                del self.entry_prices[symbol]
                del self.entry_costs[symbol]

        return realized_pnl

    def position_size(self, symbol: str) -> float:
        return self.balances.positions.get(symbol, 0.0)

    def entry_price(self, symbol: str) -> float:
        return self.entry_prices.get(symbol, 0.0)
