"""Group 1 acceptance: store roundtrip + seeded config versioning."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from halyrd_api.models import (
    Chip,
    EquitySnapshot,
    EvaluationConfig,
    JournalEntry,
    Trade,
    Watchlist,
    WatchlistEntry,
)
from halyrd_api.seed import seed_agent
from halyrd_api.store import Store


@pytest.fixture
async def store(tmp_path):
    db_path = str(tmp_path / "test.db")
    store = Store(db_path)
    await store.connect()
    await store.migrate()
    yield store
    await store.close()


async def test_store_roundtrip(store: Store) -> None:
    agent_id = "agent-1"
    await store.create_agent(agent_id, "Test Agent")
    config = await store.create_config_version(
        evaluation_config=EvaluationConfig(),
        watchlist=Watchlist(entries=[WatchlistEntry(symbol="CAKE", fee_bps=25.0)]),
        starting_balance=1_000.0,
    )

    now = datetime.now(UTC)
    trade = Trade(
        ts=now,
        pair="CAKE/USDT",
        side="buy",
        size=10.0,
        entry=2.5,
        exit=2.7,
        pnl=2.0,
        fees=0.1,
        hold_s=300,
        risk_pct=1.0,
        phase="paper",
        config_version_id=config.id,
    )
    await store.insert_trade(trade)

    snapshot = EquitySnapshot(
        ts=now,
        equity=1_002.0,
        phase="paper",
        dd_from_peak=-0.1,
        config_version_id=config.id,
    )
    await store.insert_equity_snapshot(snapshot)

    entry = JournalEntry(
        ts=now,
        type="executed",
        tags=[Chip.EXECUTED.value],
        body="Bought CAKE",
    )
    await store.insert_journal_entry(entry)

    trades = await store.get_trades()
    assert len(trades) == 1
    assert trades[0].pair == "CAKE/USDT"
    assert trades[0].config_version_id == config.id

    snapshots = await store.get_equity_snapshots()
    assert len(snapshots) == 1
    assert snapshots[0].equity == 1_002.0
    assert snapshots[0].config_version_id == config.id

    entries, _ = await store.get_journal_entries()
    assert len(entries) == 1
    assert entries[0].body == "Bought CAKE"


async def test_seed_creates_root_config_version(store: Store) -> None:
    config_id = await seed_agent(store, agent_id="seed-1")

    agent = await store.get_agent("seed-1")
    assert agent is not None
    assert agent.active_config_version_id == config_id
    assert agent.phase == "paper"

    config = await store.get_config_version(config_id)
    assert config is not None
    assert config.parent_id is None
    assert config.evaluation_config.max_drawdown_pct == 30.0
    assert len(config.watchlist.entries) == 4
    assert config.starting_balance == 10_000.0

    eval_state = await store.get_evaluation_state()
    assert eval_state is not None
    assert eval_state["state"] == "Evaluating"
    assert eval_state["window_start"] is not None


async def test_config_versions_outcome_attribution(store: Store) -> None:
    await seed_agent(store, agent_id="seed-2")
    agent = await store.get_agent("seed-2")
    config_id = agent.active_config_version_id

    now = datetime.now(UTC)
    await store.insert_trade(
        Trade(
            ts=now,
            pair="CAKE/USDT",
            side="buy",
            size=1.0,
            entry=1.0,
            exit=1.1,
            pnl=0.1,
            fees=0.01,
            hold_s=100,
            risk_pct=0.5,
            phase="paper",
            config_version_id=config_id,
        ),
    )
    await store.insert_equity_snapshot(
        EquitySnapshot(
            ts=now,
            equity=10_000.1,
            phase="paper",
            dd_from_peak=0.0,
            config_version_id=config_id,
        ),
    )

    versions = await store.get_config_versions()
    assert len(versions) == 1
    assert versions[0].id == config_id

    # Outcome is not auto-computed by the store; verify the attribution column instead.
    trades = await store.get_trades()
    assert all(t.config_version_id == config_id for t in trades)
    snapshots = await store.get_equity_snapshots()
    assert all(s.config_version_id == config_id for s in snapshots)


async def test_seeded_agent_identity_defaults_to_unregistered(store: Store) -> None:
    await seed_agent(store, agent_id="seed-identity-1")
    agent = await store.get_agent("seed-identity-1")
    assert agent is not None
    assert agent.erc8004_token_id is None
    assert agent.profile_uri is None


async def test_set_agent_identity_round_trips(store: Store) -> None:
    await seed_agent(store, agent_id="seed-identity-2")

    await store.set_agent_identity(
        "seed-identity-2", token_id="42", profile_uri="https://example.com/profile/42"
    )

    agent = await store.get_agent("seed-identity-2")
    assert agent is not None
    assert agent.erc8004_token_id == "42"
    assert agent.profile_uri == "https://example.com/profile/42"


async def test_dependent_tables_have_no_agent_id_column(store: Store) -> None:
    await seed_agent(store, agent_id="seed-3")
    dependent_tables = [
        "config_versions",
        "evaluation_state",
        "trades",
        "equity_snapshots",
        "journal",
        "risk_blocks",
    ]
    for table in dependent_tables:
        async with store._conn.execute(f"PRAGMA table_info({table})") as cursor:
            rows = await cursor.fetchall()
        columns = {row["name"] for row in rows}
        assert "agent_id" not in columns, f"{table} still has agent_id"

    async with store._conn.execute("SELECT COUNT(*) AS n FROM agents") as cursor:
        row = await cursor.fetchone()
    assert row["n"] == 1
