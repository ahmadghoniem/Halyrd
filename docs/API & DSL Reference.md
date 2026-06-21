# API & DSL Reference

> **Machine-detail appendix** for implementers and OpenSpec. Rationale lives in [[Halyrd — Architecture]] and [[Halyrd — Frontend]]; this doc holds the precise contracts they link to: §1 quote & fill model, §2 data model, §3 `SignalEngine` + strategy spec, §4 backend↔frontend API surface.
>
> **Scope legend** — every subsection is tagged:
> - 🔵 **BUILD NOW** — on the critical path to the live window (build before Jun 28).
> - 🟡 **ROADMAP** — product direction; the interfaces are designed for it now, but it is **not built** before launch. Do not let roadmap items consume critical-path time.
>
> The guiding rule: *Halyrd is a real product demoed at the hackathon.* We design every seam so the roadmap drops in cleanly, but we only **build** the BUILD-NOW tier for Jun 22–28.

---

## §1 Quote & fill model (BSC)

### Decisions

- 🔵 **TWAK is the single quote source for both paper and live.** The verifier calls TWAK's own routed quote (`twak swap … --quote-only`, best-execution across routes) and that one `VerifiedQuote` feeds **both** `PaperExecutor` and `LiveExecutor`. This is the honesty lever: paper and live cannot drift because they price off the identical source (Architecture §2 — the brain can't tell paper from live). It is also *less code* than a bespoke on-chain quoter, and TWAK already routes v2/v3/stable correctly.
- 🔵 **Fee filter** on the verified quote (`expected_edge > N × total_cost`). 🟡 A cheap `pre_check()` pre-stage (CMC mid + static cost) that gates whether a quote is fetched is added in **2b** — it resolves the signal→quote circularity only when quoting costs money/latency; with the Spine's free replay quotes it earns nothing, so the Spine runs single-stage.
- 🔵 **Skip-and-journal on quote failure — never fall back to CMC mid.** Falling back to mid would silently reintroduce the dishonest fill the verifier exists to prevent.
- 🟡 **QuoterV2 / Smart Router as an optional cross-check.** A direct PancakeSwap QuoterV2 `eth_call` can later cross-check TWAK's quote (divergence guard) for extra safety. Verified contracts (BscScan 2026-06-17): QuoterV2 `0xB048Bbc1Ee6b733FFfCFb9e9CeF7375518e25997`, Smart Router `0x13f4EA83D0bd40E75C8222255bc855a974568Dd4`. Not needed while TWAK is the source of truth.

### Pipeline sequence

```
SignalEngine.generate()
  → fee_filter.pre_check()    # 🟡 2b only — skipped in the Spine (replay quotes are free)
  → QuoteVerifier.verify()    # TWAK --quote-only → executable price + impact + real fee/gas
  → fee_filter.check()        # real: verified price, swap fee bps, gas-in-USD, slippage
  → risk_engine.evaluate()    # policy veto (drawdown, streak, eligibility) — sees the costed order
  → executor.execute()        # paper: model fill on verified quote · live: TWAK swap
```

### Source roles

| Source | Role | Tier |
|---|---|---|
| CMC spot / OHLCV | Signal input + cheap pre-filter mid + gas-in-USD (BNB/USD) — never the fill price | 🔵 |
| **TWAK `quote()` (`--quote-only`)** | The executable quote; basis for paper fills **and** live swaps | 🔵 |
| QuoterV2 / Smart Router (`eth_call`) | Optional independent cross-check vs TWAK | 🟡 |

### Config

```yaml
QuoteVerifierConfig:
  max_quote_divergence_bps: 75   # |verified vs CMC mid| > this → veto (QUOTE_DIVERGENCE). Placeholder — calibrate (see TODO)
  max_block_age_s: 12            # quote staleness guard → veto (QUOTE_STALE)
  slippage_bps: 50               # pessimistic paper slippage applied to verified price
  min_edge_cost_multiple: 3      # fee_filter: expected_edge > N × total_cost
```

### Interfaces

```python
from dataclasses import dataclass
from typing import Protocol, Literal

Side = Literal["buy", "sell"]

@dataclass(frozen=True)
class VerifiedQuote:
    pair: str
    side: Side
    amount_in: float
    amount_out: float
    exec_price: float          # amount_out / amount_in, from the quote source
    price_impact_bps: float
    fee_bps: float             # pool/route fee
    gas_usd: float             # estimated gas in USD (BNB price × gas units)
    block_age_s: float
    source: Literal["twak", "quoterv2", "replay"]

class QuoteVerifier(Protocol):
    def verify(self, pair: str, side: Side, amount_in: float) -> VerifiedQuote: ...
    # raises QuoteStale, QuoteDivergence, InsufficientLiquidity

class Executor(Protocol):
    market_mode: Literal["spot", "futures"]
    def quote(self, pair: str, side: Side, amount: float) -> VerifiedQuote: ...
    def execute(self, order) -> "Fill": ...
    def portfolio(self) -> "Balances": ...
```

**PaperExecutor fill model** (pessimistic, on the verified quote — never CMC mid):

```
# Order shape (spot):
#   buy:  { symbol, side: "buy",  notional_usd }  → Fill.size = base tokens received
#   sell: { symbol, side: "sell", size }           → Fill.size = base tokens sold
#
# Fill.size is always base-token quantity; portfolio positions are token-denominated.
# When a quote was already verified for the fee filter, pass it into execute()
# to avoid a second fetch (required for live/2b quote parity).

fill_price = verified.exec_price × (1 + slippage_bps/1e4)   # buy: higher; sell: lower
notional   = Fill.size × fill_price                          # USD value of the fill
fill_cost  = notional × (verified.fee_bps/1e4) + verified.gas_usd
# price_impact_bps is already baked into exec_price by the quote source at this size
```

**Fee filter tie-in:** `expected_edge_usd > min_edge_cost_multiple × (fee_usd + gas_usd + slippage_usd)`, every cost term from `VerifiedQuote`. Because `gas_usd` is a fixed per-trade cost, the filter naturally throttles trade frequency by account size (capital-agnostic, D5).

### TODO (deferred, not a blocker)
- 🔵 **Calibrate `max_quote_divergence_bps`** (placeholder 75 = 0.75%). Before live week: run paper ~1 day, log per-cycle TWAK-vs-CMC-mid gap on the real watchlist, set the threshold above normal noise. A measurement, not a whiteboard decision.

---

## §2 Data model (single agent now, lifecycle built in)

### Decisions

- 🔵 **Single-agent schema.** An `agents` singleton row holds the one seeded agent's identity/status; the dependent tables (trades, equity_snapshots, journal, risk_blocks, evaluation_state, config_versions) carry **no** `agent_id`. *(De-fleeted in the `single-agent` change; the prior fleet-shaped schema was YAGNI for a single-agent product.)*
- 🔵 **Evaluation lifecycle is real and demoable.** This is Halyrd's core narrative — *prove risk discipline in paper, then graduate to live.* An append-only event log records the lifecycle; the agent genuinely transitions PAPER→ELIGIBLE→LIVE during the competition.
- 🔵 **Versioned config lineage.** `config_versions` rows form a per-agent linked list via `parent_config_id`, exactly one active. Each strategy edit is a new version with a reason — this is also where a §3 strategy spec lives.
- 🟡 **Multi-agent fleet.** N agents, per-agent wallets/identities, fleet list + cross-agent ranking ("desk manager"). Parked post-hackathon (D10); re-introducing `agent_id` is a localized migration when it lands, not a standing tax on the single-agent build.

### Entity model

```
Platform (singleton: global settings, RPC, LLM keys)
└── Agent (1 now · 1..N roadmap)            # wallet, ERC-8004 identity, state machine
    ├── ConfigVersion (1..N, exactly one active)   🔵
    │     parent_config_id                  # per-agent lineage
    │     market_mode: spot|futures
    │     strategy_spec                      # §3 YAML (or null for a stub engine)
    │     evaluation_config                  # presets §4 of Architecture
    │     watchlist                          # versioned tradeable universe
    ├── EvaluationState                      🔵  # state: PAPER|ELIGIBLE|LIVE|DEMOTED + window/floor counters
    └── LifecycleEvent (append-only log)     🔵
          kind: PROMOTE|DEMOTE|RE_APPROVE|KILL|VERSION_NEW
          rule_fired?, tx_hash?, ts
```

Per-table rule: 🔵 the `agents` table holds exactly one row; `evaluation_state` is a singleton; dependent tables carry `config_version_id` where relevant for attribution but **no** `agent_id`. (`lifecycle_events`, added in Change #2b, is likewise single-agent-shaped.)

### Trade-offs
- The single-agent schema drops the per-table `agent_id` noise. The fleet (🟡) re-adds it via a localized migration when it's actually built — paid then, not now.
- Per-agent wallet/identity isolation (🟡) is the expensive part of the fleet — not the data model. That's why multi-agent spawn stays roadmap: the model is cheap, the orchestration (N wallets, N TWAK sessions, N x402 budgets) is not.

---

## §3 SignalEngine & strategy spec (full vision, lean build)

### Decisions

- 🔵 **`SignalEngine` Protocol is the seam the whole backend is built against** (D19), so nothing waits on a profitable strategy — a stub satisfies it from day one and any later strategy is just another implementation.
- 🔵 **Strategies are a declarative YAML spec** (`StrategySpec`) — indicators + thresholds + entry/exit + regime filter — parsed into a parameterized `SignalEngine`. This YAML **is the Track 2 deliverable** (a backtestable strategy spec authored by a CMC Skill) and Track 1 loads the same YAML into the live engine. One artifact, both tracks.
- 🔵 **`market_mode` is the required first field**, chosen before authoring. The parser refuses to emit a spot engine that can produce `SHORT`.
- 🔵 **Light validation only:** schema-valid, `market_mode`/signal consistency (`SHORT` in spot → reject `MARKET_MODE_MISMATCH`), look-ahead guard (no field needing future bars), fee-blind guard (negative expectancy after fees → reject). These are simple checks, not a pipeline.
- 🟡 **Authoring intelligence (kept simple when built):** the CMC Skill suggests bounded edits (title · rationale · exact DSL change), the user picks → new config version → re-backtest. A single OOS run at a "prove it" gate, LLM-blind, with the attempt count shown for transparency (not an elaborate seal). Overfit guard = cap free params. **Build the spec + backtest now; layer the authoring loop only if time allows.**
- 🟡 **Vetted Python plugins** as a power-user path. Arbitrary LLM-authored Python is never executed.

### SignalEngine interface 🔵

```python
from typing import Protocol

class SignalEngine(Protocol):
    def generate(self, market: "MarketSnapshot") -> "Signal": ...           # BUY|SELL|HOLD|STAND_ASIDE (spot); +SHORT|CLOSE_SHORT (futures)
    def should_exit(self, position, market: "MarketSnapshot") -> tuple[bool, str]: ...  # (exit?, reason)

# Implementations:
#   RandomSignalEngine     🔵 proves the loop end-to-end
#   HeuristicSignalEngine  🔵 RSI + momentum + Fear & Greed — the leading mean-reversion hypothesis (D13)
#   CompiledSpecEngine     🔵 parses a StrategySpec YAML into a parameterized engine
```

### StrategySpec format 🔵

```yaml
StrategySpec:
  market_mode: spot              # REQUIRED, first. spot|futures
  name: "mean-reversion-v1"
  signals:                       # allowed types gated by market_mode
    entry:                       # spot: BUY/SELL(exit-to-USDT)/HOLD/STAND_ASIDE · futures: +SHORT/CLOSE_SHORT
      all_of:
        - { indicator: price_vs_sma, op: "<=", value: -0.05, window: 48 }
        - { indicator: rsi,          op: "<=", value: 25,    window: 14 }
        - { indicator: fear_greed,   op: "<=", value: 40 }
    exit:
      any_of:
        - { indicator: price_vs_sma, op: ">=", value: 0.0 }
        - { indicator: rsi,          op: ">=", value: 65 }
  regime_filter:                 # "don't trade trends" guard
    stand_aside_when:
      - { indicator: funding_rate, op: ">=", value: 0.03 }
  params: { position_size_pct: 90, max_concurrent: 1 }
```

### Human-in-the-loop spawn gate 🟡

```
backtest OOS expectancy_after_fees > 0
AND closed_trades >= trade_floor
AND max_dd within EvaluationConfig cap
THEN user explicitly reviews results and confirms spawn
```

### Trade-offs
- The YAML caps what can be expressed — that's the point: an always-backtestable, always-safe surface beats a powerful one you can't trust. The ceiling rises later via plugins, not by letting an LLM write Python.
- Biggest residual risk is overfitting the in-sample window. Mitigation (🟡): the authoring loop only ever shows the LLM in-sample; OOS runs once at the gate; the version history surfaces the attempt count (transparency, not prevention).

---

## §4 Backend ↔ frontend API surface

### Decisions

- 🔵 **Flat single-agent paths.** The one agent is implicit — resources live at root (`/agent`, `/trades`, `/evaluation`, …), with no `/agents/{id}` or `/agents/current` prefix. Multi-agent fleet routing is parked post-hackathon (D10); re-prefixing is a contract change paid then.
- 🔵 **Push for live, REST for load + history + actions.** WebSocket carries everything that streams; REST seeds initial state and handles mutations.
- 🔵 **WS auth:** open on localhost (single user, single machine) — no token. Revisit if ever served off-host.
- 🔵 **Metrics live inside `/evaluation`.** There is no standalone `/metrics` endpoint; the canonical `Metrics` shape is a field on `GET /evaluation`. In PAPER mode in-sample/OOS and regime split serialize `null`.

### REST (🔵 = build now · 🟡 = roadmap)

```
GET    /agent                → Agent{ id, name, status, phase, market_mode, last_heartbeat }   🔵
GET    /equity               ?from&to&interval → EquitySnapshot[]{ ts, equity, phase, dd_from_peak }  🔵
GET    /trades               ?phase=paper|live|all → Trade[]{ ts, pair, side, size, entry, exit, pnl, fees, hold_s, risk_pct, phase }  🔵
GET    /journal              ?cursor&limit → { entries[]{ ts, type, tags[], body }, next_cursor }   🔵
GET    /evaluation           → { state, objectives[], window_days_elapsed, trade_floor, eligible, metrics: Metrics }  🔵
  Metrics = { net_return_pct, max_drawdown_pct, expectancy, trades_per_day, win_rate, ratio_avg_win_loss,
              in_sample: {...}|null, out_of_sample: {...}|null, regime_split: {...}|null }
GET    /risk/objectives      → Objective[]{ rule, current, limit, headroom_pct }   🔵
GET    /risk/blocks          → Block[]{ ts, layer: policy|physics, rule, reason, order_ref }  🔵
GET    /watchlist/candidates → ranked candidates + recommended presets (count-based: Top 3/4/5)   🔵
PUT    /watchlist            commit selection → new ConfigVersion         🔵
GET    /config/versions      → ConfigVersion[]{ id, parent_id, params_summary, run_period, outcome }  🔵 (read)
GET    /agent/identity       → { erc8004_token_id, profile_uri, bscscan_url }  🟡 (Change #2a)
PATCH  /config              {evaluation_config_patch} → new ConfigVersion  🟡 (Change #3)
POST   /promote             {force?} → { status:"LIVE", first_tx_hash } | 409 NOT_ELIGIBLE   🟡 (Change #2b)
POST   /demote              → { status:"PAPER" }                         🟡 (Change #2b)
POST   /kill-switch         {confirm} → { twak_session:"revoked" }       🟡 (Change #2b)
POST   /agents                      {strategy_config, evaluation_config} → Agent  🟡 (fleet, post-hackathon)
POST   /backtests                   {strategy_spec} → { backtest_id }            🟡
GET    /backtests/{id}              → { status, metrics, passed_gate }           🟡
GET    /indicators                  → Indicator[]                                🟡
```

### WebSocket `/ws`

The client subscribes to a single flat `/ws`; per-agent routing is parked with the fleet (D10).

| Event | Payload | Tier |
|---|---|---|
| `snapshot` | `ts, equity, phase, dd_from_peak, daily_dd_used` | 🔵 |
| `trade` | `ts, pair, side, size, price, pnl, fees, phase, journal_ref` | 🔵 |
| `journal_entry` | `ts, type, tags[], body` | 🔵 |
| `risk_veto` | `ts, rule, reason, order_ref` (policy layer) | 🔵 |
| `status_change` | `ts, from, to` | 🔵 (PAPER ↔ ELIGIBLE/Evaluating in this slice) |
| `twak_block` | `ts, rule, reason, order_ref` (physics layer) | 🟡 (Change #2b) |
| `promotion` / `demotion` | `ts, first_tx_hash` / `ts, rule, scope, relock_until?` | 🟡 (Change #2b) |
| `quote_rejected` | `ts, pair, reason: divergence|stale|liquidity, detail` | 🟡 (Change #2b — journaled in Spine but not pushed) |

### Error codes

| Code | When | Frontend behaviour |
|---|---|---|
| `RISK_VETO` 🔵 | policy layer blocked a trade | journal line + risk panel flash |
| `QUOTE_DIVERGENCE` 🔵 | verified vs CMC mid over threshold | journal skip line |
| `QUOTE_STALE` 🔵 | quote/block too old | journal skip line |
| `INSUFFICIENT_LIQUIDITY` 🔵 | quote revert / impact blowout | journal skip line |
| `MARKET_MODE_MISMATCH` 🔵 | spec mode ≠ executor mode | block spawn, inline warning (§3) |
| `TWAK_BLOCK` 🔵 (live) | signing layer refused | physics column flash |
| `NOT_ELIGIBLE` 🔵 (live) | promote without ELIGIBLE + no force | force-promote modal |
| `DEMOTED` 🔵 (live) | live breach demoted agent | amber banner + rule name |

### Transport

| Data | Transport |
|---|---|
| Equity ticks, trades, journal, vetoes, state | WS push |
| Initial load, history, version history | REST |
| Risk objectives | WS push on change; REST on load |
| Actions (promote/demote/kill) | REST POST; confirmation echoed on WS |
| RPC / API health | REST poll 30s |

---

## Open items
- 🔵 Calibrate `max_quote_divergence_bps` against a day of logged TWAK-vs-CMC spreads (§1 TODO).
- 🟡 When the fleet ships, decide whether the Promotion Controller also *ranks agents against each other* — keep cross-agent ranking out of the schema until then.
