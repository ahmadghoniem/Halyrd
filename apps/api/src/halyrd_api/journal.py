"""Deterministic-template journal writer (LLM off the money path)."""

from __future__ import annotations

from datetime import UTC, datetime

from halyrd_api.models import Chip, JournalEntry, JournalType


class JournalWriter:
    """Writes plain-English journal entries for every action and inaction."""

    def __init__(self, writer: object | None = None) -> None:
        # writer is a placeholder for an optional LLM prose layer (deferred).
        self.writer = writer

    def _entry(self, type_: JournalType, tags: list[str], body: str) -> JournalEntry:
        return JournalEntry(ts=datetime.now(UTC), type=type_, tags=tags, body=body)

    def executed(
        self,
        symbol: str,
        side: str,
        size: float,
        price: float,
        pnl: float | None = None,
    ) -> JournalEntry:
        body = f"{'Bought' if side == 'buy' else 'Sold'} {size:.4f} {symbol} @ {price:.4f}"
        if pnl is not None:
            body += f" (PnL ${pnl:.2f})"
        return self._entry("executed", [Chip.EXECUTED.value], body)

    def skipped_fee(self, symbol: str, edge: float, cost: float) -> JournalEntry:
        return self._entry(
            "skipped",
            [Chip.SKIPPED.value],
            f"Skipped {symbol}: expected edge ${edge:.2f} < 3× cost ${cost:.2f}",
        )

    def skipped_quote(self, symbol: str, reason: str) -> JournalEntry:
        return self._entry(
            "quote_skip",
            [Chip.SKIPPED.value],
            f"Skipped {symbol}: quote failed ({reason})",
        )

    def risk_veto(self, symbol: str, rule: str, reason: str) -> JournalEntry:
        return self._entry(
            "risk_veto",
            [Chip.RISK.value],
            f"Blocked {symbol}: {rule} — {reason}",
        )

    def status(self, from_state: str, to_state: str) -> JournalEntry:
        return self._entry(
            "status",
            [],
            f"Evaluation state changed from {from_state} to {to_state}",
        )

    def breach(self, rule: str, reason: str) -> JournalEntry:
        return self._entry(
            "risk_veto",
            [Chip.RISK.value],
            f"Breach logged: {rule} — {reason}",
        )
