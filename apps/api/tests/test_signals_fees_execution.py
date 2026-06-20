"""Group 3 acceptance: signal stub, fee filter, paper execution."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from halyrd_api.execution import PaperExecutor
from halyrd_api.fees import FeeFilter
from halyrd_api.market import ReplayFeed, ReplaySeries
from halyrd_api.models import MarketSnapshot, Signal
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import QuoteVerifierConfig
from halyrd_api.signals import RandomSignalEngine


def test_stub_never_shorts_spot() -> None:
    engine = RandomSignalEngine(seed=1)
    snapshot = MarketSnapshot(symbol="CAKE", ts=datetime.now(UTC), price=2.0)
    for _ in range(100):
        signal = engine.generate(snapshot)
        assert signal.side in {"BUY", "SELL", "HOLD", "STAND_ASIDE"}
        assert signal.side != "SHORT"
        engine.advance()


def test_random_signal_includes_expected_edge() -> None:
    engine = RandomSignalEngine(seed=7)
    snapshot = MarketSnapshot(symbol="CAKE", ts=datetime.now(UTC), price=2.0)
    signal = engine.generate(snapshot)
    assert signal.expected_edge_usd > 0


def test_paper_fill_pessimistic() -> None:
    feed = ReplayFeed({"CAKE": ReplaySeries(prices=[2.0], fee_bps=[25.0], gas_usd=[0.5])})
    portfolio = Portfolio.from_cash(10_000.0)
    executor = PaperExecutor(feed, portfolio, config=QuoteVerifierConfig(slippage_bps=50))

    fill = executor.execute({"symbol": "CAKE", "side": "buy", "notional_usd": 100.0})
    portfolio.apply_fill(fill)

    # Fill price is worse than mid for a buy.
    assert fill.fill_price > 2.0
    # Buy size is the base-token quantity received (notional / fill price), not USD.
    assert fill.size == pytest.approx(100.0 / fill.fill_price)
    # Cost includes fee + gas.
    assert fill.fill_cost > fill.gas_usd
    assert portfolio.position_size("CAKE") > 0
    # Spending $100 notional must not overdraw a $10k book.
    assert 9_800.0 < portfolio.balances.cash < 10_000.0


def test_paper_executor_rejects_short() -> None:
    feed = ReplayFeed({"CAKE": ReplaySeries(prices=[2.0])})
    portfolio = Portfolio.from_cash(10_000.0)
    executor = PaperExecutor(feed, portfolio)

    with pytest.raises(ValueError, match="SHORT"):
        executor.execute({"symbol": "CAKE", "side": "short", "notional_usd": 100.0})


def test_fee_filter_rejects_small_edge() -> None:
    config = QuoteVerifierConfig(slippage_bps=50)
    feed = ReplayFeed(
        {"CAKE": ReplaySeries(prices=[100.0], fee_bps=[100.0], gas_usd=[5.0])},
        config,
    )
    quote = feed.verify("CAKE/USDT", "buy", 100.0)

    filter_ok = FeeFilter(min_edge_cost_multiple=3.0, slippage_bps=50)
    filter_strict = FeeFilter(min_edge_cost_multiple=3.0, slippage_bps=50)

    # High edge passes.
    big_edge = Signal(symbol="CAKE", side="BUY", expected_edge_usd=50.0)
    assert filter_ok.check(big_edge, quote, "buy", 100.0) is True

    # Tiny edge fails: fee=1, gas=5, slippage=0.5 → total=6.5, 3×=19.5 > 0.5 edge.
    small_edge = Signal(symbol="CAKE", side="BUY", expected_edge_usd=0.5)
    assert filter_strict.check(small_edge, quote, "buy", 100.0) is False
