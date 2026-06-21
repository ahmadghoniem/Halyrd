"""Domain models for the Halyrd paper trading agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Enums / literals
# ---------------------------------------------------------------------------

MarketMode = Literal["spot", "futures"]
PromotionMode = Literal["manual", "auto"]
Preset = Literal["conservative", "balanced", "aggressive", "custom"]
SignalSide = Literal["BUY", "SELL", "HOLD", "STAND_ASIDE"]
JournalType = Literal["executed", "skipped", "risk_veto", "quote_skip", "status"]
EvaluationStateValue = Literal["ELIGIBLE", "Evaluating"]


class Chip(StrEnum):
    """Journal tag chips surfaced by the dashboard."""

    EXECUTED = "EXECUTED"
    SKIPPED = "SKIPPED"
    RISK = "RISK"
    PROMOTION = "PROMOTION"
    DEMOTION = "DEMOTION"


# ---------------------------------------------------------------------------
# Core market / quote / execution models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Signal:
    """Output of a SignalEngine for one asset."""

    symbol: str
    side: SignalSide
    expected_edge_usd: float = 0.0
    reason: str = ""


@dataclass(frozen=True)
class MarketSnapshot:
    """Price/context snapshot for a single asset."""

    symbol: str
    ts: datetime
    price: float  # CMC/replay mid; never used for fills


@dataclass(frozen=True)
class VerifiedQuote:
    """Executable quote from the verifier — the only price that may produce a fill."""

    pair: str
    side: Literal["buy", "sell"]
    amount_in: float
    amount_out: float
    exec_price: float  # amount_out / amount_in
    price_impact_bps: float
    fee_bps: float
    gas_usd: float
    block_age_s: float
    block_number: int = 0
    source: Literal["twak", "quoterv2", "replay"] = "replay"


@dataclass(frozen=True)
class Fill:
    """Result of executor.execute()."""

    symbol: str
    side: Literal["buy", "sell"]
    size: float
    fill_price: float
    fill_cost: float
    fees: float
    gas_usd: float
    ts: datetime
    phase: str = "paper"


@dataclass
class Balances:
    """Virtual spot portfolio."""

    cash: float
    positions: dict[str, float] = field(default_factory=dict)

    def equity(self, prices: dict[str, float]) -> float:
        """Mark-to-market equity. Missing prices are treated as 0."""
        position_value = sum(
            qty * prices.get(symbol, 0.0) for symbol, qty in self.positions.items()
        )
        return self.cash + position_value

    def is_flat(self) -> bool:
        return not self.positions or all(q == 0 for q in self.positions.values())


# ---------------------------------------------------------------------------
# Config / watchlist
# ---------------------------------------------------------------------------


class EvaluationConfig(BaseModel):
    """Risk thresholds and eligibility settings."""

    model_config = ConfigDict(extra="ignore")

    market_mode: MarketMode = "spot"
    preset: Preset = "balanced"

    max_drawdown_pct: float = 30.0  # hackathon live-window ceiling
    daily_drawdown_pct: float = 8.0
    max_consecutive_losses: int = 4
    eval_window_days: int = 7
    trade_floor: int = 10

    promotion_mode: PromotionMode = "manual"

    # Futures-only placeholders (not wired in Spine)
    max_leverage: float | None = None
    funding_cost_aware: bool = False


class WatchlistEntry(BaseModel):
    """One selected token with its resolved fee tier."""

    symbol: str
    fee_bps: float


class Watchlist(BaseModel):
    """Tradeable universe carried on a ConfigVersion."""

    entries: list[WatchlistEntry]


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


class InSampleOosMetrics(BaseModel):
    """Subset used for in-sample / out-of-sample split."""

    net_return_pct: float | None = None
    max_drawdown_pct: float | None = None
    win_rate: float | None = None


class RegimeSplit(BaseModel):
    """Placeholder for regime-conditional performance."""

    trending: InSampleOosMetrics | None = None
    ranging: InSampleOosMetrics | None = None


class Metrics(BaseModel):
    """Canonical metrics shape — one yardstick for backtest and live KPI strip."""

    net_return_pct: float | None = None
    max_drawdown_pct: float | None = None
    expectancy: float | None = None
    trades_per_day: float | None = None
    win_rate: float | None = None
    ratio_avg_win_loss: float | None = None

    in_sample: InSampleOosMetrics | None = None
    out_of_sample: InSampleOosMetrics | None = None
    regime_split: RegimeSplit | None = None


# ---------------------------------------------------------------------------
# Persistence / event models
# ---------------------------------------------------------------------------


class EquitySnapshot(BaseModel):
    """Hourly mark-to-market snapshot."""

    ts: datetime
    equity: float
    phase: str
    dd_from_peak: float
    config_version_id: str | None = None


class Trade(BaseModel):
    """Closed trade record."""

    ts: datetime
    pair: str
    side: str
    size: float
    entry: float
    exit: float
    pnl: float
    fees: float
    hold_s: int
    risk_pct: float
    phase: str
    config_version_id: str | None = None
    journal_ref: str | None = None


class JournalEntry(BaseModel):
    """Explain-every-action journal line."""

    ts: datetime
    type: JournalType
    tags: list[str]
    body: str


class RiskBlock(BaseModel):
    """A policy or physics-layer block recorded for the risk panel."""

    ts: datetime
    layer: Literal["policy", "physics"]
    rule: str
    reason: str
    order_ref: str | None = None


class ConfigVersion(BaseModel):
    """One versioned parameter set for the agent."""

    id: str
    parent_id: str | None = None
    created_at: datetime
    market_mode: MarketMode
    preset: Preset
    evaluation_config: EvaluationConfig
    watchlist: Watchlist
    starting_balance: float
    params_summary: str
    run_period: dict[str, Any] = Field(default_factory=dict)
    outcome: dict[str, Any] = Field(default_factory=dict)


class Agent(BaseModel):
    """Agent identity/status as exposed by the API."""

    id: str
    name: str
    status: str
    phase: str
    market_mode: MarketMode
    last_heartbeat: datetime | None = None
    active_config_version_id: str | None = None
    erc8004_token_id: str | None = None
    profile_uri: str | None = None


# ---------------------------------------------------------------------------
# Protocols / seams
# ---------------------------------------------------------------------------


class QuoteVerifier(Protocol):
    def verify(
        self, pair: str, side: Literal["buy", "sell"], amount_in: float
    ) -> VerifiedQuote: ...


class SignalEngine(Protocol):
    def generate(self, market: MarketSnapshot) -> Signal: ...
    def should_exit(
        self, symbol: str, entry_price: float, market: MarketSnapshot
    ) -> tuple[bool, str]: ...


class Executor(Protocol):
    market_mode: MarketMode

    def quote(self, pair: str, side: Literal["buy", "sell"], amount: float) -> VerifiedQuote: ...
    def execute(self, order: dict[str, Any]) -> Fill: ...
    def portfolio(self) -> Balances: ...


class LiquiditySource(Protocol):
    """Ranks the eligible universe by liquidity; runs off the money path."""

    async def rank(self) -> list[WatchlistEntry]: ...


class CapitalSource(Protocol):
    """Resolves starting capital; fixture in Spine, real wallet in 2b."""

    async def fetch_balance(self) -> float: ...
