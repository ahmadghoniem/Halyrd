"""SQLite persistence layer — fleet-shaped schema, single seeded agent for now."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import aiosqlite

from halyrd_api.models import (
    Agent,
    ConfigVersion,
    EquitySnapshot,
    EvaluationConfig,
    EvaluationStateValue,
    JournalEntry,
    RiskBlock,
    Trade,
    Watchlist,
)

DB_PATH = "halyrd.db"

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

MIGRATIONS = [
    """
    CREATE TABLE IF NOT EXISTS agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        phase TEXT NOT NULL DEFAULT 'paper',
        market_mode TEXT NOT NULL DEFAULT 'spot',
        last_heartbeat TEXT,
        active_config_version_id TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS config_versions (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        parent_id TEXT,
        market_mode TEXT NOT NULL,
        preset TEXT NOT NULL,
        evaluation_config_json TEXT NOT NULL,
        watchlist_json TEXT NOT NULL,
        starting_balance REAL NOT NULL,
        params_summary TEXT NOT NULL,
        run_period_json TEXT NOT NULL DEFAULT '{}',
        outcome_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (agent_id) REFERENCES agents(id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS evaluation_state (
        agent_id TEXT PRIMARY KEY,
        state TEXT NOT NULL DEFAULT 'Evaluating',
        window_start TEXT,
        window_days_elapsed INTEGER NOT NULL DEFAULT 0,
        trade_count INTEGER NOT NULL DEFAULT 0,
        consecutive_losses INTEGER NOT NULL DEFAULT 0,
        last_reset_ts TEXT,
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (agent_id) REFERENCES agents(id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS trades (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        config_version_id TEXT,
        ts TEXT NOT NULL,
        pair TEXT NOT NULL,
        side TEXT NOT NULL,
        size REAL NOT NULL,
        entry REAL NOT NULL,
        exit REAL NOT NULL,
        pnl REAL NOT NULL,
        fees REAL NOT NULL,
        hold_s INTEGER NOT NULL,
        risk_pct REAL NOT NULL,
        phase TEXT NOT NULL,
        journal_ref TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id),
        FOREIGN KEY (config_version_id) REFERENCES config_versions(id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS equity_snapshots (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        config_version_id TEXT,
        ts TEXT NOT NULL,
        equity REAL NOT NULL,
        phase TEXT NOT NULL,
        dd_from_peak REAL NOT NULL,
        FOREIGN KEY (agent_id) REFERENCES agents(id),
        FOREIGN KEY (config_version_id) REFERENCES config_versions(id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS journal (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        ts TEXT NOT NULL,
        type TEXT NOT NULL,
        tags_json TEXT NOT NULL,
        body TEXT NOT NULL,
        FOREIGN KEY (agent_id) REFERENCES agents(id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS risk_blocks (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        ts TEXT NOT NULL,
        layer TEXT NOT NULL,
        rule TEXT NOT NULL,
        reason TEXT NOT NULL,
        order_ref TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id)
    );
    """,
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _new_id() -> str:
    return uuid.uuid4().hex


# ---------------------------------------------------------------------------
# Store class
# ---------------------------------------------------------------------------


class Store:
    def __init__(self, db_path: str = DB_PATH) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    async def migrate(self) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        for migration in MIGRATIONS:
            await self._conn.execute(migration)
        await self._conn.commit()

    # -----------------------------------------------------------------------
    # Agents
    # -----------------------------------------------------------------------

    async def create_agent(
        self,
        agent_id: str,
        name: str,
        status: str = "active",
        phase: str = "paper",
        market_mode: str = "spot",
    ) -> Agent:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        now = _iso(_now())
        await self._conn.execute(
            """
            INSERT INTO agents (id, name, status, phase, market_mode, last_heartbeat, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (agent_id, name, status, phase, market_mode, now, now),
        )
        await self._conn.commit()
        agent = await self.get_agent(agent_id)
        assert agent is not None
        return agent

    async def get_agent(self, agent_id: str) -> Agent | None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        async with self._conn.execute(
            "SELECT * FROM agents WHERE id = ?", (agent_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        return Agent(
            id=row["id"],
            name=row["name"],
            status=row["status"],
            phase=row["phase"],
            market_mode=row["market_mode"],
            last_heartbeat=_parse_iso(row["last_heartbeat"]) if row["last_heartbeat"] else None,
            active_config_version_id=row["active_config_version_id"],
        )

    async def set_active_config_version(self, agent_id: str, config_version_id: str) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            "UPDATE agents SET active_config_version_id = ? WHERE id = ?",
            (config_version_id, agent_id),
        )
        await self._conn.commit()

    async def heartbeat(self, agent_id: str) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            "UPDATE agents SET last_heartbeat = ? WHERE id = ?",
            (_iso(_now()), agent_id),
        )
        await self._conn.commit()

    # -----------------------------------------------------------------------
    # Config versions
    # -----------------------------------------------------------------------

    async def create_config_version(
        self,
        agent_id: str,
        evaluation_config: EvaluationConfig,
        watchlist: Watchlist,
        starting_balance: float,
        parent_id: str | None = None,
    ) -> ConfigVersion:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        config_id = _new_id()
        now = _now()
        params_summary = _build_params_summary(evaluation_config, watchlist)
        await self._conn.execute(
            """
            INSERT INTO config_versions
            (id, agent_id, parent_id, market_mode, preset, evaluation_config_json,
             watchlist_json, starting_balance, params_summary, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                config_id,
                agent_id,
                parent_id,
                evaluation_config.market_mode,
                evaluation_config.preset,
                evaluation_config.model_dump_json(),
                watchlist.model_dump_json(),
                starting_balance,
                params_summary,
                _iso(now),
            ),
        )
        await self._conn.commit()
        version = await self.get_config_version(config_id)
        assert version is not None
        return version

    async def get_config_version(self, config_version_id: str) -> ConfigVersion | None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        async with self._conn.execute(
            "SELECT * FROM config_versions WHERE id = ?", (config_version_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_config_version(row)

    async def get_config_versions(self, agent_id: str) -> list[ConfigVersion]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        async with self._conn.execute(
            "SELECT * FROM config_versions WHERE agent_id = ? ORDER BY created_at",
            (agent_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        versions = [_row_to_config_version(row) for row in rows]
        # Fill run_period ended_at from next version's created_at
        for i, version in enumerate(versions):
            ended_at = versions[i + 1].created_at if i + 1 < len(versions) else None
            version.run_period = {
                "started_at": version.created_at,
                "ended_at": ended_at,
            }
        return versions

    async def update_config_version_outcome(
        self, config_version_id: str, outcome: dict[str, Any]
    ) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            "UPDATE config_versions SET outcome_json = ? WHERE id = ?",
            (json.dumps(outcome), config_version_id),
        )
        await self._conn.commit()

    # -----------------------------------------------------------------------
    # Evaluation state
    # -----------------------------------------------------------------------

    async def get_evaluation_state(self, agent_id: str) -> dict[str, Any] | None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        async with self._conn.execute(
            "SELECT * FROM evaluation_state WHERE agent_id = ?", (agent_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        return {
            "agent_id": row["agent_id"],
            "state": row["state"],
            "window_start": _parse_iso(row["window_start"]) if row["window_start"] else None,
            "window_days_elapsed": row["window_days_elapsed"],
            "trade_count": row["trade_count"],
            "consecutive_losses": row["consecutive_losses"],
            "last_reset_ts": _parse_iso(row["last_reset_ts"]) if row["last_reset_ts"] else None,
            "updated_at": _parse_iso(row["updated_at"]),
        }

    async def ensure_evaluation_state(
        self, agent_id: str, window_start: datetime | None = None
    ) -> dict[str, Any]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        existing = await self.get_evaluation_state(agent_id)
        if existing is not None:
            return existing
        now = _now()
        await self._conn.execute(
            """
            INSERT INTO evaluation_state (
                agent_id, state, window_start, window_days_elapsed,
                trade_count, consecutive_losses, last_reset_ts, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                agent_id,
                "Evaluating",
                _iso(window_start or now),
                0,
                0,
                0,
                _iso(now),
                _iso(now),
            ),
        )
        await self._conn.commit()
        state = await self.get_evaluation_state(agent_id)
        assert state is not None
        return state

    async def update_evaluation_state(
        self,
        agent_id: str,
        state: EvaluationStateValue | None = None,
        window_days_elapsed: int | None = None,
        trade_count: int | None = None,
        consecutive_losses: int | None = None,
        last_reset_ts: datetime | None = None,
    ) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        fields: list[str] = []
        values: list[Any] = []
        if state is not None:
            fields.append("state = ?")
            values.append(state)
        if window_days_elapsed is not None:
            fields.append("window_days_elapsed = ?")
            values.append(window_days_elapsed)
        if trade_count is not None:
            fields.append("trade_count = ?")
            values.append(trade_count)
        if consecutive_losses is not None:
            fields.append("consecutive_losses = ?")
            values.append(consecutive_losses)
        if last_reset_ts is not None:
            fields.append("last_reset_ts = ?")
            values.append(_iso(last_reset_ts))
        if not fields:
            return
        fields.append("updated_at = ?")
        values.append(_iso(_now()))
        values.append(agent_id)
        await self._conn.execute(
            f"UPDATE evaluation_state SET {', '.join(fields)} WHERE agent_id = ?",
            values,
        )
        await self._conn.commit()

    # -----------------------------------------------------------------------
    # Trades
    # -----------------------------------------------------------------------

    async def insert_trade(self, agent_id: str, trade: Trade) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            """
            INSERT INTO trades (
                id, agent_id, config_version_id, ts, pair, side, size,
                entry, exit, pnl, fees, hold_s, risk_pct, phase, journal_ref
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _new_id(),
                agent_id,
                trade.config_version_id,
                _iso(trade.ts),
                trade.pair,
                trade.side,
                trade.size,
                trade.entry,
                trade.exit,
                trade.pnl,
                trade.fees,
                trade.hold_s,
                trade.risk_pct,
                trade.phase,
                trade.journal_ref,
            ),
        )
        await self._conn.commit()

    async def get_trades(
        self,
        agent_id: str,
        phase: str | None = None,
        limit: int = 1000,
    ) -> list[Trade]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        sql = "SELECT * FROM trades WHERE agent_id = ?"
        params: list[Any] = [agent_id]
        if phase is not None:
            sql += " AND phase = ?"
            params.append(phase)
        sql += " ORDER BY ts DESC LIMIT ?"
        params.append(limit)
        async with self._conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_trade(row) for row in rows]

    # -----------------------------------------------------------------------
    # Equity snapshots
    # -----------------------------------------------------------------------

    async def insert_equity_snapshot(self, agent_id: str, snapshot: EquitySnapshot) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            """
            INSERT INTO equity_snapshots
            (id, agent_id, config_version_id, ts, equity, phase, dd_from_peak)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _new_id(),
                agent_id,
                snapshot.config_version_id,
                _iso(snapshot.ts),
                snapshot.equity,
                snapshot.phase,
                snapshot.dd_from_peak,
            ),
        )
        await self._conn.commit()

    async def get_equity_snapshots(
        self,
        agent_id: str,
        from_ts: datetime | None = None,
        to_ts: datetime | None = None,
    ) -> list[EquitySnapshot]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        sql = "SELECT * FROM equity_snapshots WHERE agent_id = ?"
        params: list[Any] = [agent_id]
        if from_ts is not None:
            sql += " AND ts >= ?"
            params.append(_iso(from_ts))
        if to_ts is not None:
            sql += " AND ts <= ?"
            params.append(_iso(to_ts))
        sql += " ORDER BY ts ASC"
        async with self._conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_equity_snapshot(row) for row in rows]

    # -----------------------------------------------------------------------
    # Journal
    # -----------------------------------------------------------------------

    async def insert_journal_entry(self, agent_id: str, entry: JournalEntry) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            """
            INSERT INTO journal (id, agent_id, ts, type, tags_json, body)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                _new_id(),
                agent_id,
                _iso(entry.ts),
                entry.type,
                json.dumps(entry.tags),
                entry.body,
            ),
        )
        await self._conn.commit()

    async def get_journal_entries(
        self, agent_id: str, cursor: str | None = None, limit: int = 100
    ) -> tuple[list[JournalEntry], str | None]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        # Order by (ts, rowid) so entries sharing a timestamp within a single tick
        # paginate deterministically. The cursor encodes both as "ts|rowid".
        sql = "SELECT rowid AS _rid, * FROM journal WHERE agent_id = ?"
        params: list[Any] = [agent_id]
        if cursor is not None:
            ts_part, _, rid_part = cursor.partition("|")
            sql += " AND (ts < ? OR (ts = ? AND rowid < ?))"
            params.extend([ts_part, ts_part, int(rid_part) if rid_part else 0])
        sql += " ORDER BY ts DESC, rowid DESC LIMIT ?"
        params.append(limit + 1)
        async with self._conn.execute(sql, params) as cursor_obj:
            rows = list(await cursor_obj.fetchall())
        entries = [_row_to_journal_entry(row) for row in rows[:limit]]
        next_cursor: str | None = None
        if len(rows) > limit:
            last = rows[limit - 1]
            next_cursor = f"{last['ts']}|{last['_rid']}"
        return entries, next_cursor

    # -----------------------------------------------------------------------
    # Risk blocks
    # -----------------------------------------------------------------------

    async def insert_risk_block(self, agent_id: str, block: RiskBlock) -> None:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        await self._conn.execute(
            """
            INSERT INTO risk_blocks (id, agent_id, ts, layer, rule, reason, order_ref)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _new_id(),
                agent_id,
                _iso(block.ts),
                block.layer,
                block.rule,
                block.reason,
                block.order_ref,
            ),
        )
        await self._conn.commit()

    async def get_risk_blocks(self, agent_id: str, limit: int = 1000) -> list[RiskBlock]:
        if self._conn is None:
            raise RuntimeError("Store not connected")
        async with self._conn.execute(
            "SELECT * FROM risk_blocks WHERE agent_id = ? ORDER BY ts DESC LIMIT ?",
            (agent_id, limit),
        ) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_risk_block(row) for row in rows]


# ---------------------------------------------------------------------------
# Row mappers
# ---------------------------------------------------------------------------


def _row_to_config_version(row: aiosqlite.Row) -> ConfigVersion:
    return ConfigVersion(
        id=row["id"],
        agent_id=row["agent_id"],
        parent_id=row["parent_id"],
        created_at=_parse_iso(row["created_at"]),
        market_mode=row["market_mode"],
        preset=row["preset"],
        evaluation_config=EvaluationConfig.model_validate_json(row["evaluation_config_json"]),
        watchlist=Watchlist.model_validate_json(row["watchlist_json"]),
        starting_balance=row["starting_balance"],
        params_summary=row["params_summary"],
        run_period=json.loads(row["run_period_json"]),
        outcome=json.loads(row["outcome_json"]),
    )


def _row_to_trade(row: aiosqlite.Row) -> Trade:
    return Trade(
        ts=_parse_iso(row["ts"]),
        pair=row["pair"],
        side=row["side"],
        size=row["size"],
        entry=row["entry"],
        exit=row["exit"],
        pnl=row["pnl"],
        fees=row["fees"],
        hold_s=row["hold_s"],
        risk_pct=row["risk_pct"],
        phase=row["phase"],
        config_version_id=row["config_version_id"],
        journal_ref=row["journal_ref"],
    )


def _row_to_equity_snapshot(row: aiosqlite.Row) -> EquitySnapshot:
    return EquitySnapshot(
        ts=_parse_iso(row["ts"]),
        equity=row["equity"],
        phase=row["phase"],
        dd_from_peak=row["dd_from_peak"],
        config_version_id=row["config_version_id"],
    )


def _row_to_journal_entry(row: aiosqlite.Row) -> JournalEntry:
    return JournalEntry(
        ts=_parse_iso(row["ts"]),
        type=row["type"],
        tags=json.loads(row["tags_json"]),
        body=row["body"],
    )


def _row_to_risk_block(row: aiosqlite.Row) -> RiskBlock:
    return RiskBlock(
        ts=_parse_iso(row["ts"]),
        layer=row["layer"],
        rule=row["rule"],
        reason=row["reason"],
        order_ref=row["order_ref"],
    )


def _build_params_summary(evaluation_config: EvaluationConfig, watchlist: Watchlist) -> str:
    return (
        f"{evaluation_config.preset.title()} · {len(watchlist.entries)} tokens · "
        f"{evaluation_config.market_mode} · DD {evaluation_config.daily_drawdown_pct}%/"
        f"{evaluation_config.max_drawdown_pct}% · pos 90%"
    )
