"""Group 5 acceptance: paper loop tick behavior."""

from __future__ import annotations

import inspect

import pytest

import halyrd_api.loop as loop_module
from halyrd_api.events import EventHub
from halyrd_api.execution import PaperExecutor
from halyrd_api.fees import FeeFilter
from halyrd_api.journal import JournalWriter
from halyrd_api.loop import PaperLoop
from halyrd_api.market import ReplayFeed, ReplaySeries
from halyrd_api.models import Watchlist
from halyrd_api.portfolio import Portfolio
from halyrd_api.quotes import QuoteVerifierConfig
from halyrd_api.risk import RiskEngine
from halyrd_api.seed import seed_agent
from halyrd_api.signals import ConstantSignalEngine
from halyrd_api.store import Store


@pytest.fixture
async def store(tmp_path):
    db_path = str(tmp_path / "loop.db")
    store = Store(db_path)
    await store.connect()
    await store.migrate()
    yield store
    await store.close()


async def _make_loop(
    store: Store,
    signal_engine,
    prices: dict[str, float],
    watchlist_symbols: list[str] | None = None,
) -> PaperLoop:
    config_id = await seed_agent(store, agent_id="loop-agent", starting_balance=10_000.0)
    config = await store.get_config_version(config_id)
    watchlist = config.watchlist
    if watchlist_symbols:
        watchlist = Watchlist(
            entries=[e for e in config.watchlist.entries if e.symbol in watchlist_symbols]
        )

    feed = ReplayFeed(
        {s: ReplaySeries(prices=[prices[s]]) for s in [e.symbol for e in watchlist.entries]},
        QuoteVerifierConfig(slippage_bps=50, max_quote_divergence_bps=100),
    )
    portfolio = Portfolio.from_cash(config.starting_balance)
    executor = PaperExecutor(feed, portfolio, config=QuoteVerifierConfig(slippage_bps=50))
    risk = RiskEngine(config.evaluation_config)
    events = EventHub()
    journal = JournalWriter()
    eval_state = await store.ensure_evaluation_state()

    return PaperLoop(
        store=store,
        config_version_id=config_id,
        watchlist=watchlist,
        starting_balance=config.starting_balance,
        signal_engine=signal_engine,
        feed=feed,
        fee_filter=FeeFilter(min_edge_cost_multiple=3.0, slippage_bps=50),
        executor=executor,
        risk_engine=risk,
        portfolio=portfolio,
        events=events,
        journal=journal,
        eval_state=eval_state,
    )


async def test_one_cycle_completes(store: Store) -> None:
    loop = await _make_loop(
        store,
        ConstantSignalEngine("BUY", expected_edge_usd=5.0),
        prices={"CAKE": 2.0, "BNB": 300.0, "BTCB": 50_000.0, "USDT": 1.0},
    )

    await loop.tick()

    snapshots = await store.get_equity_snapshots()
    assert len(snapshots) >= 1

    entries, _ = await store.get_journal_entries()
    assert len(entries) >= 1


async def test_cycle_skip_and_journal_on_quote_fail(store: Store) -> None:
    loop = await _make_loop(
        store,
        ConstantSignalEngine("BUY", expected_edge_usd=5.0),
        prices={"CAKE": 2.0},
        watchlist_symbols=["CAKE"],
    )
    # Force stale quotes on every tick.
    loop.feed.series["CAKE"].block_age_s = [20.0]

    await loop.tick()

    entries, _ = await store.get_journal_entries()
    assert any("quote failed" in e.body for e in entries)


async def test_loop_picks_highest_edge_asset_under_single_position(store: Store) -> None:
    # Use a very large edge so the fee filter clears on a 90% position.
    loop = await _make_loop(
        store,
        ConstantSignalEngine("BUY", expected_edge_usd=500.0),
        prices={"CAKE": 2.0, "BNB": 300.0},
        watchlist_symbols=["CAKE", "BNB"],
    )

    await loop.tick()

    # With a single position limit, one of the two should be held.
    position = loop.portfolio.open_position()
    assert position in {"CAKE", "BNB"}
    # A second tick must not open another position while one is open.
    await loop.tick()
    assert loop.portfolio.open_position() == position


async def test_buy_sizes_in_usd_notional_not_token_count(store: Store) -> None:
    # Regression: a buy must deploy ~90% of equity in USD, not buy `equity*0.9`
    # whole tokens (which over-leverages and drives cash negative).
    loop = await _make_loop(
        store,
        ConstantSignalEngine("BUY", expected_edge_usd=500.0),
        prices={"CAKE": 2.0},
        watchlist_symbols=["CAKE"],
    )

    await loop.tick()

    assert loop.portfolio.open_position() == "CAKE"
    cash = loop.portfolio.balances.cash
    # Cash must stay positive and reflect ~10% left after a 90% deployment.
    assert 0.0 < cash < 2_000.0
    # Position notional must be ~90% of the book, not ~180%.
    qty = loop.portfolio.position_size("CAKE")
    notional = qty * loop.portfolio.entry_price("CAKE")
    assert 8_000.0 < notional < 9_500.0


# ---------------------------------------------------------------------------
# Group 3 acceptance: identity registration is off the money path
# ---------------------------------------------------------------------------


def test_loop_module_does_not_import_identity_module() -> None:
    """Regression: the scheduler cycle must never import the identity wrapper.

    Registration is a one-shot, out-of-band action — not per-tick work. This
    inspects `loop.py`'s own module source for any reference to the identity
    wrapper, guarding against it being silently wired into the trading cycle.
    """
    source = inspect.getsource(loop_module)
    assert "identity" not in source
    assert "bnbagent" not in source


async def test_cycle_completes_when_identity_registration_always_fails(
    store: Store, monkeypatch
) -> None:
    """A scheduler cycle must complete (trade executes/skips, journal written)
    even if identity registration is mocked to always raise — registration
    failures must never block, delay, or alter the trading loop."""
    from halyrd_api import identity as identity_module

    def _always_raises(*args: object, **kwargs: object) -> object:
        raise RuntimeError("simulated bnbagent SDK failure")

    monkeypatch.setattr(identity_module, "register_agent", _always_raises)

    loop = await _make_loop(
        store,
        ConstantSignalEngine("BUY", expected_edge_usd=500.0),
        prices={"CAKE": 2.0},
        watchlist_symbols=["CAKE"],
    )

    # The cycle must complete normally — the loop never calls into identity.
    await loop.tick()

    assert loop.portfolio.open_position() == "CAKE"

    snapshots = await store.get_equity_snapshots()
    assert len(snapshots) >= 1

    entries, _ = await store.get_journal_entries()
    assert len(entries) >= 1

    # Confirm the mock genuinely always raises (sanity on the patch itself) —
    # the loop completing above despite this proves it never calls into identity.
    with pytest.raises(RuntimeError, match="simulated bnbagent SDK failure"):
        identity_module.register_agent()
