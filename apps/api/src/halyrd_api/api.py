"""REST routers for the Spine."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from halyrd_api.liquidity import FixtureLiquiditySource
from halyrd_api.models import (
    EquitySnapshot,
    EvaluationConfig,
    JournalEntry,
    Metrics,
    Watchlist,
    WatchlistEntry,
)
from halyrd_api.risk import RiskEngine
from halyrd_api.seed import SEED_AGENT_ID
from halyrd_api.store import Store

router = APIRouter()

# Derived-URL config for GET /agent/identity — env-overridable, never persisted.
# Defaults point at BSC testnet (per design.md D17/3.10); the registry contract
# address is unset until the ERC-8004 registry is deployed, so BscScan links
# fall back to a plain tx/address-less explorer base.
BSCSCAN_TESTNET_BASE_URL = os.environ.get("BSCSCAN_TESTNET_BASE_URL", "https://testnet.bscscan.com")
ERC8004_REGISTRY_ADDRESS = os.environ.get("ERC8004_REGISTRY_ADDRESS", "")
DASHBOARD_BASE_URL = os.environ.get("DASHBOARD_BASE_URL", "http://localhost:3000")


def get_store(request: Request) -> Store:
    return request.app.state.store  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class AgentOut(BaseModel):
    id: str
    name: str
    status: str
    phase: str
    market_mode: str
    last_heartbeat: datetime | None = None


class AgentIdentityOut(BaseModel):
    erc8004_token_id: str | None = None
    profile_uri: str | None = None
    bscscan: str | None = None
    track_record_url: str | None = None


class EquitySnapshotOut(BaseModel):
    ts: datetime
    equity: float
    phase: str
    dd_from_peak: float


class TradeOut(BaseModel):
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


class JournalPage(BaseModel):
    entries: list[JournalEntry]
    next_cursor: str | None = None


class ObjectiveOut(BaseModel):
    rule: str
    current: float
    limit: float
    headroom_pct: float


class RiskBlockOut(BaseModel):
    ts: datetime
    layer: str
    rule: str
    reason: str
    order_ref: str | None = None


class WatchlistCandidatesOut(BaseModel):
    candidates: list[WatchlistEntry]
    presets: list[dict[str, Any]]


class ConfigVersionOut(BaseModel):
    id: str
    parent_id: str | None = None
    params_summary: str
    run_period: dict[str, Any]
    outcome: dict[str, Any]


class EvaluationOut(BaseModel):
    state: str
    objectives: list[ObjectiveOut]
    window_days_elapsed: int
    trade_floor: int
    eligible: bool
    metrics: Metrics


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _downsample(snapshots: list[EquitySnapshot], interval: str) -> list[EquitySnapshotOut]:
    if interval in ("raw", "") or not snapshots:
        return [
            EquitySnapshotOut(ts=s.ts, equity=s.equity, phase=s.phase, dd_from_peak=s.dd_from_peak)
            for s in snapshots
        ]

    interval_seconds = {
        "15m": 15 * 60,
        "1h": 60 * 60,
        "4h": 4 * 60 * 60,
        "1d": 24 * 60 * 60,
    }.get(interval)
    if interval_seconds is None:
        raise HTTPException(status_code=400, detail=f"Invalid interval: {interval}")

    buckets: dict[int, list[EquitySnapshot]] = {}
    for s in snapshots:
        bucket = int(s.ts.timestamp() // interval_seconds)
        buckets.setdefault(bucket, []).append(s)

    out: list[EquitySnapshotOut] = []
    for bucket in sorted(buckets):
        rows = buckets[bucket]
        out.append(
            EquitySnapshotOut(
                ts=rows[-1].ts,
                equity=rows[-1].equity,  # last (close)
                phase=rows[-1].phase,
                dd_from_peak=min(r.dd_from_peak for r in rows),  # worst drawdown
            )
        )
    return out


def _compute_objectives(
    evaluation_config: EvaluationConfig,
    max_dd_pct: float,
    daily_dd_used: float,
    consecutive_losses: int,
) -> list[ObjectiveOut]:
    return [
        ObjectiveOut(
            rule="max_drawdown",
            current=max_dd_pct,
            limit=evaluation_config.max_drawdown_pct,
            headroom_pct=evaluation_config.max_drawdown_pct - max_dd_pct,
        ),
        ObjectiveOut(
            rule="daily_drawdown",
            current=daily_dd_used,
            limit=evaluation_config.daily_drawdown_pct,
            headroom_pct=evaluation_config.daily_drawdown_pct - daily_dd_used,
        ),
        ObjectiveOut(
            rule="consecutive_losses",
            current=consecutive_losses,
            limit=evaluation_config.max_consecutive_losses,
            headroom_pct=evaluation_config.max_consecutive_losses - consecutive_losses,
        ),
    ]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/agent", response_model=AgentOut)
async def get_current_agent(store: Store = Depends(get_store)) -> AgentOut:
    agent = await store.get_agent(SEED_AGENT_ID)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return AgentOut(
        id=agent.id,
        name=agent.name,
        status=agent.status,
        phase=agent.phase,
        market_mode=agent.market_mode,
        last_heartbeat=agent.last_heartbeat,
    )


def _derive_bscscan_url(token_id: str) -> str:
    """BscScan testnet link for the registered ERC-8004 token.

    Links to the registry contract's address page with the token id as a
    query hint when a registry address is configured; otherwise falls back
    to a search-by-token-id deep link so the URL is still useful pre-deploy.
    """
    if ERC8004_REGISTRY_ADDRESS:
        return f"{BSCSCAN_TESTNET_BASE_URL}/token/{ERC8004_REGISTRY_ADDRESS}?a={token_id}"
    return f"{BSCSCAN_TESTNET_BASE_URL}/search?q={token_id}"


def _derive_track_record_url(token_id: str) -> str:
    return f"{DASHBOARD_BASE_URL}/agent/{token_id}/track-record"


@router.get("/agent/identity", response_model=AgentIdentityOut)
async def get_agent_identity(store: Store = Depends(get_store)) -> AgentIdentityOut:
    agent = await store.get_agent(SEED_AGENT_ID)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    if agent.erc8004_token_id is None:
        # Explicit "unregistered" state — 200, not 404 (design.md decision).
        return AgentIdentityOut(erc8004_token_id=None, profile_uri=None)

    return AgentIdentityOut(
        erc8004_token_id=agent.erc8004_token_id,
        profile_uri=agent.profile_uri,
        bscscan=_derive_bscscan_url(agent.erc8004_token_id),
        track_record_url=_derive_track_record_url(agent.erc8004_token_id),
    )


@router.get("/equity", response_model=list[EquitySnapshotOut])
async def get_equity(
    from_ts: datetime | None = Query(None, alias="from"),
    to_ts: datetime | None = Query(None, alias="to"),
    interval: str = Query("raw"),
    store: Store = Depends(get_store),
) -> list[EquitySnapshotOut]:
    snapshots = await store.get_equity_snapshots(from_ts=from_ts, to_ts=to_ts)
    return _downsample(snapshots, interval)


@router.get("/trades", response_model=list[TradeOut])
async def get_trades(
    phase: str | None = Query(None),
    store: Store = Depends(get_store),
) -> list[TradeOut]:
    trades = await store.get_trades(phase=phase)
    return [
        TradeOut(
            ts=t.ts,
            pair=t.pair,
            side=t.side,
            size=t.size,
            entry=t.entry,
            exit=t.exit,
            pnl=t.pnl,
            fees=t.fees,
            hold_s=t.hold_s,
            risk_pct=t.risk_pct,
            phase=t.phase,
        )
        for t in trades
    ]


@router.get("/journal", response_model=JournalPage)
async def get_journal(
    cursor: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    store: Store = Depends(get_store),
) -> JournalPage:
    entries, next_cursor = await store.get_journal_entries(cursor=cursor, limit=limit)
    return JournalPage(entries=entries, next_cursor=next_cursor)


@router.get("/evaluation", response_model=EvaluationOut)
async def get_evaluation(store: Store = Depends(get_store)) -> EvaluationOut:
    agent = await store.get_agent(SEED_AGENT_ID)
    if agent is None or agent.active_config_version_id is None:
        raise HTTPException(status_code=404, detail="Agent not seeded")

    config = await store.get_config_version(agent.active_config_version_id)
    eval_state = await store.get_evaluation_state()
    if config is None or eval_state is None:
        raise HTTPException(status_code=404, detail="Evaluation state not found")

    trades = await store.get_trades(phase="paper", limit=10_000)
    snapshots = await store.get_equity_snapshots()
    risk_engine = RiskEngine(config.evaluation_config)
    state, metrics_dict = risk_engine.compute_eligibility(
        trades,
        snapshots,
        window_days_elapsed=eval_state["window_days_elapsed"],
        starting_balance=config.starting_balance,
    )

    max_dd_pct = metrics_dict["max_drawdown_pct"]
    daily_dd_used = 0.0
    if snapshots:
        daily_dd_used = -min(s.dd_from_peak for s in snapshots) if snapshots else 0.0

    metrics = Metrics(
        net_return_pct=metrics_dict.get("net_return_pct"),
        max_drawdown_pct=metrics_dict.get("max_drawdown_pct"),
        expectancy=metrics_dict.get("expectancy"),
        trades_per_day=metrics_dict.get("trades_per_day"),
        win_rate=metrics_dict.get("win_rate"),
        ratio_avg_win_loss=metrics_dict.get("ratio_avg_win_loss"),
        in_sample=None,
        out_of_sample=None,
        regime_split=None,
    )

    objectives = _compute_objectives(
        config.evaluation_config,
        max_dd_pct=max_dd_pct,
        daily_dd_used=daily_dd_used,
        consecutive_losses=eval_state["consecutive_losses"],
    )

    return EvaluationOut(
        state=state,
        objectives=objectives,
        window_days_elapsed=eval_state["window_days_elapsed"],
        trade_floor=config.evaluation_config.trade_floor,
        eligible=state == "ELIGIBLE",
        metrics=metrics,
    )


@router.get("/risk/objectives", response_model=list[ObjectiveOut])
async def get_risk_objectives(store: Store = Depends(get_store)) -> list[ObjectiveOut]:
    evaluation = await get_evaluation(store)
    return evaluation.objectives


@router.get("/risk/blocks", response_model=list[RiskBlockOut])
async def get_risk_blocks(
    limit: int = Query(1000, ge=1, le=10_000),
    store: Store = Depends(get_store),
) -> list[RiskBlockOut]:
    blocks = await store.get_risk_blocks(limit=limit)
    return [
        RiskBlockOut(
            ts=b.ts,
            layer=b.layer,
            rule=b.rule,
            reason=b.reason,
            order_ref=b.order_ref,
        )
        for b in blocks
    ]


@router.get("/watchlist/candidates", response_model=WatchlistCandidatesOut)
async def get_watchlist_candidates() -> WatchlistCandidatesOut:
    source = FixtureLiquiditySource()
    ranking = await source.rank()
    presets = [
        {"name": "Top 3", "count": 3},
        {"name": "Top 4", "count": 4},
        {"name": "Top 5", "count": 5},
    ]
    return WatchlistCandidatesOut(candidates=ranking, presets=presets)


class WatchlistCommit(BaseModel):
    symbols: list[str] = Field(..., min_length=3, max_length=5)


@router.put("/watchlist")
async def put_watchlist(
    commit: WatchlistCommit,
    request: Request,
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    agent = await store.get_agent(SEED_AGENT_ID)
    if agent is None or agent.active_config_version_id is None:
        raise HTTPException(status_code=404, detail="Agent not seeded")

    current = await store.get_config_version(agent.active_config_version_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Config version not found")

    # Resolve fee tiers from current watchlist or default.
    fee_map = {e.symbol: e.fee_bps for e in current.watchlist.entries}
    for sym in commit.symbols:
        fee_map.setdefault(sym, 25.0)

    new_watchlist = Watchlist(
        entries=[WatchlistEntry(symbol=s, fee_bps=fee_map[s]) for s in commit.symbols]
    )
    new_version = await store.create_config_version(
        evaluation_config=current.evaluation_config,
        watchlist=new_watchlist,
        starting_balance=current.starting_balance,
        parent_id=current.id,
    )
    await store.set_active_config_version(SEED_AGENT_ID, new_version.id)

    # Propagate the new config to the running loop, if one is wired up.
    loop = getattr(request.app.state, "loop", None)
    if loop is not None:
        await loop.reload_active_config()

    return {"config_version_id": new_version.id}


@router.get("/config/versions", response_model=list[ConfigVersionOut])
async def get_config_versions(store: Store = Depends(get_store)) -> list[ConfigVersionOut]:
    versions = await store.get_config_versions()
    return [
        ConfigVersionOut(
            id=v.id,
            parent_id=v.parent_id,
            params_summary=v.params_summary,
            run_period=v.run_period,
            outcome=v.outcome,
        )
        for v in versions
    ]
