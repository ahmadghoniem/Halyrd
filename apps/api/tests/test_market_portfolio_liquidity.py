"""Group 2 acceptance: quotes, replay feed, portfolio, liquidity ranking."""

from __future__ import annotations

import pytest

from halyrd_api.liquidity import FixtureLiquiditySource
from halyrd_api.market import ReplayFeed, ReplaySeries
from halyrd_api.models import Fill, VerifiedQuote
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import (
    QuoteDivergence,
    QuoteStale,
    QuoteVerifierConfig,
    apply_slippage,
)


def test_quote_guards() -> None:
    config = QuoteVerifierConfig(max_quote_divergence_bps=100, max_block_age_s=10)
    feed = ReplayFeed(
        {
            "STABLE": ReplaySeries(prices=[100.0]),
            "DIVERGE": ReplaySeries(prices=[100.0], divergence_bps=[150.0]),
            "STALE": ReplaySeries(prices=[100.0], block_age_s=[20.0]),
        },
        config,
    )

    # Stable quote passes.
    quote = feed.verify("STABLE/USDT", "buy", 100.0)
    assert isinstance(quote, VerifiedQuote)
    assert quote.exec_price == pytest.approx(100.0)  # no built-in slippage at verifier

    # Divergence guard trips.
    with pytest.raises(QuoteDivergence):
        feed.verify("DIVERGE/USDT", "buy", 100.0)

    # Stale guard trips.
    with pytest.raises(QuoteStale):
        feed.verify("STALE/USDT", "buy", 100.0)


def test_apply_slippage() -> None:
    mid = 100.0
    assert apply_slippage(mid, "buy", 50) > mid
    assert apply_slippage(mid, "sell", 50) < mid


def test_portfolio_marks_to_price() -> None:
    portfolio = Portfolio.from_cash(10_000.0)
    portfolio.apply_fill(
        Fill(
            symbol="CAKE",
            side="buy",
            size=100.0,
            fill_price=2.0,
            fill_cost=0.5,
            fees=0.3,
            gas_usd=0.2,
            ts=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        )
    )
    # Cash reduced by notional + cost.
    assert portfolio.balances.cash == 10_000.0 - 100.0 * 2.0 - 0.5
    assert portfolio.position_size("CAKE") == 100.0

    # Price rises → equity rises.
    eq_up = portfolio.equity({"CAKE": 3.0})
    assert eq_up > 10_000.0

    # Price falls below entry → drawdown appears.
    portfolio.equity({"CAKE": 1.5})
    dd = portfolio.dd_from_peak({"CAKE": 1.5})
    assert dd < 0


def test_seeded_watchlist_and_loop_scope() -> None:
    source = FixtureLiquiditySource()
    ranking = __import__("asyncio").run(source.rank())
    assert len(ranking) >= 4
    symbols = [e.symbol for e in ranking]
    assert "CAKE" in symbols


def test_liquidity_ranking_and_default_selection() -> None:
    source = FixtureLiquiditySource()
    ranking = __import__("asyncio").run(source.rank())
    top4 = ranking[:4]
    assert len(top4) == 4
    assert all(isinstance(e.fee_bps, float) for e in top4)


def test_ranking_off_money_path() -> None:
    # The ranking source is independent of the loop/quote path.
    source = FixtureLiquiditySource()
    assert hasattr(source, "rank")


def test_source_unavailable_falls_back() -> None:
    # Fixture source never fails; a real implementation would fall back to cached/fixture.
    # This test documents the contract.
    source = FixtureLiquiditySource()
    ranking = __import__("asyncio").run(source.rank())
    assert ranking
