"""Group 6 acceptance: REST + WebSocket contract."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from halyrd_api.events import EventHub
from halyrd_api.main import create_app
from halyrd_api.models import (
    Chip,
    EquitySnapshot,
    JournalEntry,
    Trade,
)
from halyrd_api.seed import seed_agent
from halyrd_api.store import Store


@asynccontextmanager
async def _noop_lifespan(app) -> AsyncGenerator[None, None]:
    yield


@pytest.fixture
def client(tmp_path):
    db_path = str(tmp_path / "api.db")
    store = Store(db_path)

    async def setup():
        await store.connect()
        await store.migrate()
        await seed_agent(store, starting_balance=10_000.0)
        # Seed equity snapshots with a deep mid-bucket trough.
        ts = datetime(2026, 6, 19, 12, 0, 0, tzinfo=UTC)
        for minute, equity, dd in [
            (0, 10_000.0, 0.0),
            (10, 9_500.0, -5.0),
            (20, 9_800.0, -2.0),
            (30, 9_900.0, -1.0),
            (40, 10_000.0, 0.0),
        ]:
            await store.insert_equity_snapshot(
                "halyrd-seed",
                EquitySnapshot(
                    ts=ts + timedelta(minutes=minute),
                    equity=equity,
                    phase="paper",
                    dd_from_peak=dd,
                    config_version_id=None,
                ),
            )
        await store.insert_trade(
            "halyrd-seed",
            Trade(
                ts=ts,
                pair="CAKE/USDT",
                side="buy",
                size=1.0,
                entry=2.0,
                exit=2.1,
                pnl=0.1,
                fees=0.01,
                hold_s=100,
                risk_pct=0.5,
                phase="paper",
            ),
        )
        await store.insert_journal_entry(
            "halyrd-seed",
            JournalEntry(ts=ts, type="executed", tags=[Chip.EXECUTED.value], body="Bought CAKE"),
        )

    app = create_app()
    app.state.store = store
    app.state.events = EventHub()
    # Disable lifespan so our fixture controls store setup/teardown.
    app.router.lifespan_context = _noop_lifespan

    import asyncio

    asyncio.run(setup())
    with TestClient(app) as client:
        yield client

    asyncio.run(store.close())


def test_api_equity_trades_journal(client: TestClient) -> None:
    r = client.get("/agents/current")
    assert r.status_code == 200
    assert r.json()["phase"] == "paper"

    r = client.get("/agents/current/trades")
    assert r.status_code == 200
    assert len(r.json()) == 1

    r = client.get("/agents/current/journal")
    assert r.status_code == 200
    assert len(r.json()["entries"]) == 1


def test_equity_interval_downsamples_preserving_worst_dd(client: TestClient) -> None:
    r = client.get("/agents/current/equity?interval=1h")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    # Bucket close equity is the last row.
    assert data[0]["equity"] == 10_000.0
    # Worst dd in bucket is -5.0.
    assert data[0]["dd_from_peak"] == -5.0


def test_watchlist_candidates_and_commit(client: TestClient) -> None:
    r = client.get("/agents/current/watchlist/candidates")
    assert r.status_code == 200
    data = r.json()
    assert len(data["candidates"]) >= 4
    assert any(p["name"] == "Top 4" for p in data["presets"])

    r = client.put("/agents/current/watchlist", json={"symbols": ["CAKE", "BNB", "BTCB"]})
    assert r.status_code == 200
    assert "config_version_id" in r.json()

    r = client.get("/agents/current/config/versions")
    assert r.status_code == 200
    versions = r.json()
    assert len(versions) == 2


def test_evaluation_includes_metrics(client: TestClient) -> None:
    r = client.get("/agents/current/evaluation")
    assert r.status_code == 200
    data = r.json()
    assert "metrics" in data
    assert data["metrics"]["net_return_pct"] is not None


def test_config_versions_read(client: TestClient) -> None:
    r = client.get("/agents/current/config/versions")
    assert r.status_code == 200
    versions = r.json()
    assert len(versions) == 1
    assert versions[0]["params_summary"]


def test_ws_pushes_snapshot_and_risk_veto(client: TestClient) -> None:
    events = client.app.state.events

    received: list[dict] = []
    events.subscribe("snapshot", received.append)
    events.subscribe("risk_veto", received.append)

    events.publish("snapshot", {"ts": datetime.now(UTC), "equity": 10_000.0})
    events.publish("risk_veto", {"ts": datetime.now(UTC), "rule": "daily_drawdown"})

    assert any(e.get("equity") == 10_000.0 for e in received)
    assert any(e.get("rule") == "daily_drawdown" for e in received)


def test_ws_endpoint_delivers_journal_entry_frame(client: TestClient) -> None:
    """Exercise the real WebSocket route end to end (accept → subscribe → send)."""
    import time

    events = client.app.state.events
    with client.websocket_connect("/ws/agents/current") as ws:
        # Give the handler a moment to subscribe before publishing.
        time.sleep(0.2)
        events.publish(
            "journal_entry",
            {
                "ts": datetime.now(UTC),  # exercises _json_safe datetime handling
                "type": "executed",
                "tags": [Chip.EXECUTED.value],
                "body": "Bought CAKE",
            },
        )
        msg = ws.receive_json()

    assert msg["type"] == "executed"
    assert msg["body"] == "Bought CAKE"
    assert isinstance(msg["ts"], str)  # datetime serialized to ISO string
