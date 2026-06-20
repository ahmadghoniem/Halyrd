"""Group 4 acceptance: risk veto, consecutive-loss stand-aside, eligibility window."""

from __future__ import annotations

from datetime import UTC, datetime

from halyrd_api.models import EquitySnapshot, EvaluationConfig, Trade
from halyrd_api.portfolio import Portfolio
from halyrd_api.risk import RiskEngine


def test_risk_veto_emitted() -> None:
    config = EvaluationConfig(
        max_drawdown_pct=30.0,
        daily_drawdown_pct=0.1,  # very tight
        max_consecutive_losses=4,
    )
    engine = RiskEngine(config)
    portfolio = Portfolio.from_cash(10_000.0)

    # Hold a CAKE position so price drops hit equity.
    from halyrd_api.models import Fill
    portfolio.apply_fill(
        Fill(
            symbol="CAKE",
            side="buy",
            size=9_000.0,
            fill_price=1.0,
            fill_cost=1.0,
            fees=0.5,
            gas_usd=0.5,
            ts=datetime.now(UTC),
        )
    )

    # Record peak, then drop price enough to breach 0.1% daily DD.
    prices = {"CAKE": 1.0}
    _ = portfolio.equity(prices)
    prices = {"CAKE": 0.9989}
    daily_peak = 10_000.0

    result = engine.evaluate_entry(
        portfolio, prices, consecutive_losses=0, daily_peak_equity=daily_peak
    )
    assert result.vetoed is True
    assert result.rule == "daily_drawdown"


def test_consecutive_loss_standaside() -> None:
    config = EvaluationConfig(max_consecutive_losses=2)
    engine = RiskEngine(config)
    portfolio = Portfolio.from_cash(10_000.0)
    result = engine.evaluate_entry(
        portfolio,
        {"CAKE": 1.0},
        consecutive_losses=2,
        daily_peak_equity=10_000.0,
    )
    assert result.vetoed is True
    assert result.rule == "consecutive_losses"


def test_eligibility_window_extends() -> None:
    config = EvaluationConfig(
        eval_window_days=7,
        trade_floor=10,
        max_drawdown_pct=30.0,
    )
    engine = RiskEngine(config)

    # Window elapsed with only 3 trades and positive expectancy.
    trades = [
        Trade(
            ts=datetime.now(UTC),
            pair="CAKE/USDT",
            side="buy",
            size=1.0,
            entry=1.0,
            exit=1.1,
            pnl=0.1,
            fees=0.01,
            hold_s=100,
            risk_pct=0.1,
            phase="paper",
        )
        for _ in range(3)
    ]
    snapshots = [
        EquitySnapshot(ts=datetime.now(UTC), equity=10_000.3, phase="paper", dd_from_peak=0.0)
    ]

    state, metrics = engine.compute_eligibility(
        trades, snapshots, window_days_elapsed=7, starting_balance=10_000.0
    )
    assert state == "Evaluating"
    assert metrics["expectancy"] > 0
    assert metrics["trades_per_day"] < 1.0  # floor not met
