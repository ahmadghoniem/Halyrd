"""Risk Engine — pre-trade policy veto + eligibility signal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from halyrd_api.models import (
    EquitySnapshot,
    EvaluationConfig,
    EvaluationStateValue,
    RiskBlock,
    Trade,
)
from halyrd_api.portfolio import Portfolio


@dataclass(frozen=True)
class VetoResult:
    vetoed: bool
    rule: str | None = None
    reason: str | None = None

    @classmethod
    def allow(cls) -> VetoResult:
        return cls(vetoed=False)

    @classmethod
    def veto(cls, rule: str, reason: str) -> VetoResult:
        return cls(vetoed=True, rule=rule, reason=reason)


class RiskEngine:
    """Policy layer: should-we? counterpart to TWAK's can-we? guardrails."""

    def __init__(self, evaluation_config: EvaluationConfig) -> None:
        self.config = evaluation_config

    # -----------------------------------------------------------------------
    # Pre-trade veto
    # -----------------------------------------------------------------------

    def evaluate_entry(
        self,
        portfolio: Portfolio,
        prices: dict[str, float],
        consecutive_losses: int,
        daily_peak_equity: float,
    ) -> VetoResult:
        """Check a proposed entry against active drawdown and streak rules."""
        current_equity = portfolio.equity(prices)

        max_dd_pct = -portfolio.dd_from_peak(prices)
        if max_dd_pct >= self.config.max_drawdown_pct:
            return VetoResult.veto(
                "max_drawdown",
                f"max DD {max_dd_pct:.2f}% >= limit {self.config.max_drawdown_pct}%",
            )

        if daily_peak_equity > 0:
            daily_dd_pct = (daily_peak_equity - current_equity) / daily_peak_equity * 100.0
            if daily_dd_pct >= self.config.daily_drawdown_pct:
                return VetoResult.veto(
                    "daily_drawdown",
                    f"daily DD {daily_dd_pct:.2f}% >= limit {self.config.daily_drawdown_pct}%",
                )

        if consecutive_losses >= self.config.max_consecutive_losses:
            return VetoResult.veto(
                "consecutive_losses",
                (
                    f"{consecutive_losses} consecutive losses "
                    f">= limit {self.config.max_consecutive_losses}"
                ),
            )

        return VetoResult.allow()

    # -----------------------------------------------------------------------
    # Post-snapshot breach handling (PAPER logs and continues)
    # -----------------------------------------------------------------------

    def evaluate_snapshot(self, snapshot: EquitySnapshot) -> list[VetoResult]:
        """Return breaches recorded on an equity snapshot."""
        breaches: list[VetoResult] = []
        dd = -snapshot.dd_from_peak
        if dd >= self.config.max_drawdown_pct:
            breaches.append(
                VetoResult.veto(
                    "max_drawdown",
                    f"snapshot DD {dd:.2f}% >= limit {self.config.max_drawdown_pct}%",
                )
            )
        return breaches

    def breach_block(self, snapshot: EquitySnapshot, rule: str, reason: str) -> RiskBlock:
        return RiskBlock(
            ts=snapshot.ts,
            layer="policy",
            rule=rule,
            reason=reason,
            order_ref=None,
        )

    # -----------------------------------------------------------------------
    # Eligibility
    # -----------------------------------------------------------------------

    def compute_eligibility(
        self,
        trades: list[Trade],
        snapshots: list[EquitySnapshot],
        window_days_elapsed: int,
        starting_balance: float,
    ) -> tuple[EvaluationStateValue, dict[str, Any]]:
        """Return EvaluationStateValue and the metrics used to decide it."""
        closed = [t for t in trades if t.phase == "paper"]
        trade_count = len(closed)

        net_return_pct = 0.0
        if snapshots and starting_balance > 0:
            net_return_pct = (snapshots[-1].equity - starting_balance) / starting_balance * 100.0

        max_dd_pct = 0.0
        if snapshots:
            max_dd_pct = max(-s.dd_from_peak for s in snapshots)

        expectancy = 0.0
        win_rate = 0.0
        if trade_count > 0:
            pnls = [t.pnl for t in closed]
            expectancy = sum(pnls) / len(pnls)
            wins = sum(1 for p in pnls if p > 0)
            win_rate = wins / len(pnls) * 100.0

        trades_per_day = trade_count / max(window_days_elapsed, 1)
        ratio = 0.0
        wins_list = [t.pnl for t in closed if t.pnl > 0]
        losses_list = [t.pnl for t in closed if t.pnl < 0]
        if wins_list and losses_list:
            ratio = (sum(wins_list) / len(wins_list)) / (
                abs(sum(losses_list)) / len(losses_list)
            )

        metrics = {
            "net_return_pct": net_return_pct,
            "max_drawdown_pct": max_dd_pct,
            "expectancy": expectancy,
            "trades_per_day": trades_per_day,
            "win_rate": win_rate,
            "ratio_avg_win_loss": ratio,
        }

        breached = max_dd_pct >= self.config.max_drawdown_pct
        floor_met = trade_count >= self.config.trade_floor
        positive_expectancy = expectancy > 0

        if breached:
            return "Evaluating", metrics
        if floor_met and positive_expectancy:
            return "ELIGIBLE", metrics
        return "Evaluating", metrics
