"""Paper trading loop — single-tick entrypoint for deterministic tests."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from halyrd_api.events import EventHub
from halyrd_api.execution import PaperExecutor
from halyrd_api.fees import FeeFilter
from halyrd_api.journal import JournalWriter
from halyrd_api.market import ReplayFeed, ReplaySeries
from halyrd_api.models import (
    EquitySnapshot,
    JournalEntry,
    MarketSnapshot,
    Trade,
    Watchlist,
)
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import InsufficientLiquidity, QuoteDivergence, QuoteStale
from halyrd_api.risk import RiskEngine
from halyrd_api.signals import RandomSignalEngine
from halyrd_api.store import Store


class PaperLoop:
    """Headless PAPER loop with deterministic single-tick entrypoint."""

    def __init__(
        self,
        store: Store,
        agent_id: str,
        config_version_id: str,
        watchlist: Watchlist,
        starting_balance: float,
        signal_engine: RandomSignalEngine,
        feed: ReplayFeed,
        fee_filter: FeeFilter,
        executor: PaperExecutor,
        risk_engine: RiskEngine,
        portfolio: Portfolio,
        events: EventHub,
        journal: JournalWriter,
        eval_state: dict[str, Any],
    ) -> None:
        self.store = store
        self.agent_id = agent_id
        self.config_version_id = config_version_id
        self.watchlist = watchlist
        self.starting_balance = starting_balance
        self.signal_engine = signal_engine
        self.feed = feed
        self.fee_filter = fee_filter
        self.executor = executor
        self.risk_engine = risk_engine
        self.portfolio = portfolio
        self.events = events
        self.journal = journal
        self.eval_state = eval_state
        self.daily_peak_equity = starting_balance
        self._daily_anchor_date: Any = None
        # symbol -> {"entry_ts": datetime, "risk_pct": float}
        self.position_meta: dict[str, dict[str, Any]] = {}

    async def tick(self) -> None:
        now = datetime.now(UTC)
        self.signal_engine.advance()
        self.feed.advance()

        # 1. Pull mids for the active watchlist.
        prices: dict[str, float] = {}
        for entry in self.watchlist.entries:
            try:
                prices[entry.symbol] = self.feed.current_mid(entry.symbol)
            except KeyError:
                continue

        # 2. Mark to market and snapshot.
        equity = self.portfolio.equity(prices)
        dd = self.portfolio.dd_from_peak(prices)

        # Daily drawdown is measured from the day's peak — reset the anchor on
        # a UTC day rollover, then ratchet the peak up within the day.
        today = now.date()
        if self._daily_anchor_date != today:
            self._daily_anchor_date = today
            self.daily_peak_equity = equity
            await self.store.update_evaluation_state(self.agent_id, last_reset_ts=now)
        if equity > self.daily_peak_equity:
            self.daily_peak_equity = equity

        snapshot = EquitySnapshot(
            ts=now,
            equity=equity,
            phase="paper",
            dd_from_peak=dd,
            config_version_id=self.config_version_id,
        )
        await self.store.insert_equity_snapshot(self.agent_id, snapshot)
        self.events.publish(
            "snapshot",
            {
                "ts": now.isoformat(),
                "equity": equity,
                "phase": "paper",
                "dd_from_peak": dd,
                "daily_dd_used": self._daily_dd_used(equity),
            },
        )

        # 3. Log breaches (paper keeps trading).
        for breach in self.risk_engine.evaluate_snapshot(snapshot):
            block = self.risk_engine.breach_block(
                snapshot, breach.rule or "", breach.reason or ""
            )
            await self.store.insert_risk_block(self.agent_id, block)
            await self._journal(self.journal.breach(breach.rule or "", breach.reason or ""))
            await self._mark_config_failed()
            self.events.publish(
                "risk_veto",
                {
                    "ts": now.isoformat(),
                    "rule": breach.rule,
                    "reason": breach.reason,
                    "order_ref": None,
                },
            )

        # 4. Trade logic: exit first, then entry if flat.
        open_symbol = self.portfolio.open_position()
        if open_symbol:
            await self._maybe_exit(open_symbol, prices, now)
        else:
            await self._evaluate_entries(prices, now)

        # 5. Recompute eligibility and emit status_change if it changed.
        await self._update_eligibility(now)

    # -----------------------------------------------------------------------
    # Internals
    # -----------------------------------------------------------------------

    def _daily_dd_used(self, equity: float) -> float:
        if self.daily_peak_equity <= 0:
            return 0.0
        return (self.daily_peak_equity - equity) / self.daily_peak_equity * 100.0

    async def _journal(self, entry: JournalEntry) -> None:
        """Persist a journal entry and push it over the WS hub."""
        await self.store.insert_journal_entry(self.agent_id, entry)
        self.events.publish(
            "journal_entry",
            {
                "ts": entry.ts.isoformat(),
                "type": entry.type,
                "tags": entry.tags,
                "body": entry.body,
            },
        )

    async def _maybe_exit(self, symbol: str, prices: dict[str, float], now: datetime) -> None:
        if symbol not in prices:
            return
        snapshot = MarketSnapshot(symbol=symbol, ts=now, price=prices[symbol])
        signal = self.signal_engine.generate(snapshot)
        should_exit, _ = self.signal_engine.should_exit(
            symbol, self.portfolio.entry_price(symbol), snapshot
        )
        if signal.side == "SELL" or should_exit:
            size = self.portfolio.position_size(symbol)
            await self._execute(symbol, "sell", size, prices, now)

    async def _evaluate_entries(self, prices: dict[str, float], now: datetime) -> None:
        equity = self.portfolio.equity(prices)

        # Risk veto is portfolio-level and candidate-independent — evaluate it once
        # per tick, not once per candidate.
        veto = self.risk_engine.evaluate_entry(
            self.portfolio,
            prices,
            self.eval_state["consecutive_losses"],
            self.daily_peak_equity,
        )
        if veto.vetoed:
            await self._journal(
                self.journal.risk_veto("-", veto.rule or "", veto.reason or "")
            )
            await self.store.insert_risk_block(
                self.agent_id,
                self.risk_engine.breach_block(
                    EquitySnapshot(
                        ts=now,
                        equity=equity,
                        phase="paper",
                        dd_from_peak=self.portfolio.dd_from_peak(prices),
                    ),
                    veto.rule or "",
                    veto.reason or "",
                ),
            )
            self.events.publish(
                "risk_veto",
                {
                    "ts": now.isoformat(),
                    "rule": veto.rule,
                    "reason": veto.reason,
                    "order_ref": None,
                },
            )
            return

        candidates: list[tuple[Any, Any, float]] = []
        for entry in self.watchlist.entries:
            symbol = entry.symbol
            if symbol not in prices:
                continue
            signal = self.signal_engine.generate(
                MarketSnapshot(symbol=symbol, ts=now, price=prices[symbol])
            )
            if signal.side != "BUY":
                continue

            budget_usd = equity * 0.9  # 90% position sizing (USD notional to deploy)
            try:
                quote = self.feed.verify(f"{symbol}/USDT", "buy", budget_usd)
            except (QuoteDivergence, QuoteStale, InsufficientLiquidity) as e:
                reason = type(e).__name__
                await self._journal(self.journal.skipped_quote(symbol, reason))
                continue

            if not self.fee_filter.check(signal, quote, "buy", budget_usd):
                cost = (
                    budget_usd * quote.fee_bps / 10_000
                    + quote.gas_usd
                    + budget_usd * self.fee_filter.slippage_bps / 10_000
                )
                await self._journal(
                    self.journal.skipped_fee(symbol, signal.expected_edge_usd, cost)
                )
                continue

            candidates.append((signal, quote, budget_usd))

        if candidates:
            # Highest expected edge; deterministic tiebreak by symbol (reverse alpha).
            signal, quote, budget_usd = max(
                candidates, key=lambda x: (x[0].expected_edge_usd, x[0].symbol)
            )
            await self._execute(signal.symbol, "buy", budget_usd, prices, now, quote=quote)

    async def _execute(
        self,
        symbol: str,
        side: str,
        amount: float,
        prices: dict[str, float],
        now: datetime,
        quote: Any | None = None,
    ) -> None:
        """Execute a fill. For buys ``amount`` is USD notional; for sells it is base size."""
        order: dict[str, Any] = {"symbol": symbol, "side": side}
        if side == "buy":
            order["notional_usd"] = amount
        else:
            order["size"] = amount

        try:
            fill = self.executor.execute(order, quote=quote)
        except (QuoteDivergence, QuoteStale, InsufficientLiquidity) as e:
            await self._journal(self.journal.skipped_quote(symbol, type(e).__name__))
            return

        entry_price_before_fill = self.portfolio.entry_price(symbol)
        entry_cost_before_fill = self.portfolio.entry_costs.get(symbol, 0.0)

        if side == "buy":
            notional = fill.size * fill.fill_price
            if notional + fill.fill_cost > self.portfolio.balances.cash:
                await self._journal(self.journal.skipped_quote(symbol, "insufficient_cash"))
                return

        realized_pnl = self.portfolio.apply_fill(fill)

        if side == "buy":
            equity_after = self.portfolio.equity(prices)
            risk_pct = (
                (fill.size * fill.fill_price) / equity_after * 100.0
                if equity_after > 0
                else 0.0
            )
            self.position_meta[symbol] = {"entry_ts": now, "risk_pct": risk_pct}
            await self._journal(
                self.journal.executed(symbol, side, fill.size, fill.fill_price)
            )
        else:
            meta = self.position_meta.pop(symbol, None)
            entry_ts = meta["entry_ts"] if meta else now
            risk_pct = meta["risk_pct"] if meta else 0.0
            hold_s = int((now - entry_ts).total_seconds())
            trade = Trade(
                ts=now,
                pair=f"{symbol}/USDT",
                side=side,
                size=fill.size,
                entry=entry_price_before_fill or fill.fill_price,
                exit=fill.fill_price,
                pnl=realized_pnl,
                fees=entry_cost_before_fill + fill.fill_cost,  # round-trip costs
                hold_s=hold_s,
                risk_pct=risk_pct,
                phase="paper",
                config_version_id=self.config_version_id,
            )
            await self.store.insert_trade(self.agent_id, trade)
            await self._update_consecutive_losses(realized_pnl)
            await self._journal(
                self.journal.executed(symbol, side, fill.size, fill.fill_price, realized_pnl)
            )
            self.events.publish(
                "trade",
                {
                    "ts": now.isoformat(),
                    "pair": trade.pair,
                    "side": trade.side,
                    "size": trade.size,
                    "price": fill.fill_price,
                    "pnl": trade.pnl,
                    "fees": trade.fees,
                    "phase": "paper",
                    "journal_ref": None,
                },
            )

    async def _update_consecutive_losses(self, pnl: float) -> None:
        if pnl < 0:
            await self.store.update_evaluation_state(
                self.agent_id,
                consecutive_losses=self.eval_state["consecutive_losses"] + 1,
            )
            self.eval_state["consecutive_losses"] += 1
        else:
            await self.store.update_evaluation_state(
                self.agent_id,
                consecutive_losses=0,
            )
            self.eval_state["consecutive_losses"] = 0

    async def _update_eligibility(self, now: datetime) -> None:
        # Advance the evaluation window (whole days since window_start).
        window_start = self.eval_state.get("window_start")
        if window_start is not None:
            elapsed = max((now - window_start).days, 0)
            if elapsed != self.eval_state["window_days_elapsed"]:
                await self.store.update_evaluation_state(
                    self.agent_id, window_days_elapsed=elapsed
                )
                self.eval_state["window_days_elapsed"] = elapsed

        trades = await self.store.get_trades(self.agent_id, phase="paper", limit=10_000)
        snapshots = await self.store.get_equity_snapshots(self.agent_id)
        state, metrics = self.risk_engine.compute_eligibility(
            trades,
            snapshots,
            window_days_elapsed=self.eval_state["window_days_elapsed"],
            starting_balance=self.starting_balance,
        )
        old_state = self.eval_state["state"]
        if state != old_state:
            await self.store.update_evaluation_state(self.agent_id, state=state)
            self.eval_state["state"] = state
            await self._journal(self.journal.status(old_state, state))
            self.events.publish(
                "status_change",
                {"ts": now.isoformat(), "from": old_state, "to": state},
            )

    async def _mark_config_failed(self) -> None:
        config = await self.store.get_config_version(self.config_version_id)
        if config is None:
            return
        outcome = dict(config.outcome)
        outcome["status"] = "failed"
        await self.store.update_config_version_outcome(self.config_version_id, outcome)

    async def reload_active_config(self) -> None:
        """Re-read the agent's active config so live edits (e.g. a new watchlist or
        tightened rule via the API) take effect without a restart.

        Positions and cash carry over; only the config-derived inputs are swapped.
        """
        agent = await self.store.get_agent(self.agent_id)
        if agent is None or agent.active_config_version_id is None:
            return
        config = await self.store.get_config_version(agent.active_config_version_id)
        if config is None:
            return
        self.config_version_id = config.id
        self.watchlist = config.watchlist
        self.risk_engine = RiskEngine(config.evaluation_config)
        # Ensure the replay feed has a series for any newly added symbol so the
        # loop can quote it; default to a flat series (skipped if it can't quote).
        for entry in config.watchlist.entries:
            if entry.symbol not in self.feed.series:
                self.feed.series[entry.symbol] = ReplaySeries(prices=[1.0])
