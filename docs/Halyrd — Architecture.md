# Halyrd — Architecture

> **One-liner:** A self-custodial trading agent that trades on paper against live markets and only graduates to real funds after it proves it can manage risk — risk limits enforced at the signing layer, not in the prompt.
> **Note on framing:** the evaluation rules (drawdown caps, proving period, eligibility criteria) happen to mirror the kind of challenge a prop firm runs. That’s a useful parallel, mentioned once — the product is an autonomous trader that earns the right to use real capital, not a prop-firm product.

## Start here (OpenSpec kickoff)

> Single entry point for a fresh build/spec session. Read this doc top-to-bottom; the canonical detail lives in the linked sections — don't re-derive it.

**What this is.** Halyrd (halyrd.xyz) — a BNB Hack entry (CMC × Trust Wallet × BNB Chain, two tracks, one stack). A self-custodial AI agent that paper-trades live markets and graduates to real funds only after proving risk discipline; hard limits enforced at the TWAK signing layer, not the prompt.
- **Track 1** — live spot agent on BSC via TWAK, scored on live PnL Jun 22–28.
- **Track 2** — a portable CMC Skill that authors backtestable `StrategySpec`s; the same skill drives the in-app builder. Due Jun 21. See [[Track 2 — CMC Strategy Skill]].

**Stack (locked, D17).** Backend = Python (FastAPI + asyncio + SQLite). Frontend = TanStack Start + React + Zustand + Recharts + Tailwind + tabler icons. Frontend↔backend over HTTP/WS; TS types generated from OpenAPI (no runtime type-sharing).

**Canonical docs (the whole set — nothing else needs reading):**
- **This doc** — components (§2–3), evaluation config (§4), tech stack (§5), build order (§7), and the API surface (Reference Appendix).
- [[Halyrd — Frontend]] — IA (three zones), screen specs, the builder flow (§4.8), Zustand stores.
- [[API & DSL Reference]] — full API request/response shapes + WS payloads, the `StrategySpec` DSL → compiler pipeline, the PancakeSwap `QuoteVerifier`, the `SignalEngine`/`Executor` interfaces, and the fleet data model.
- [[Track 2 — CMC Strategy Skill]] — the skill + validator bundle (shares the DSL schema with the app).
- `references/` — external platform docs (BNB AI Agent SDK, PancakeSwap, CMC, the hackathon brief, AISA.one). Reference shelf, not design.

**Repo & build.** Fresh repo, no code seed (D18). **Everything runs locally** (single machine, like Jesse) — no hosted infra for the hackathon. Production-grade polyglot monorepo (`apps/` + `packages/` convention, per the Turborepo best-practices reference; Turborepo/pnpm own the JS graph, the Python backend lives in `apps/api` with its own toolchain):

```
apps/dashboard        (TanStack dashboard — the product UI, runs locally with the agent)
apps/api              (Python · FastAPI + asyncio: agent loop, risk engine, executors, x402;
                        the canonical StrategySpec DSL + compiler + validator live here too)
apps/www              (Astro marketing site — halyrd.xyz: landing + /roadmap + /releases. Stub.)
apps/docs             (Astro Starlight — docs.halyrd.xyz. Stub.)
packages/api-types    (OpenAPI-generated TS bridge, per D17)
packages/ui           (shared design system: CSS tokens for all apps + React components for the dashboard)
packages/typescript-config, packages/eslint-config   (shared base configs, @repo/* namespaced)
skill/                (Track 2 submission bundle — SKILL.md + examples + README;
                        validate_spec.py is packaged from apps/api's validator, not duplicated)
openspec/             (change proposals + specs)
```

Each app owns its own `.env` (no root `.env` — keeps secrets like TWAK keys and RPC URLs scoped to the app that needs them). A top-level `justfile` runs `uv` (api) + `turbo` (JS apps) for one local boot. The public surfaces are their own apps: `apps/www` (landing + `/roadmap` + `/releases`) and `apps/docs` (docs.halyrd.xyz), both Astro, sharing only `@repo/ui` design tokens with the dashboard — complimentary surfaces (D21), scaffolded as stubs and built after the core app ships. Build order is in §7: vertical-slice-first, strategy deferred behind a pluggable `SignalEngine` stub (D19).

**OpenSpec workflow (D22).** Opus authors openspec change proposals from these settled docs; the executor implements `tasks.md` against them; the spec stays the contract — **one change proposal per slice, not per module.** The API surface ([[API & DSL Reference]] §4) and the §3.12 metrics contract seed `openspec/specs/`; proposals link to doc sections rather than duplicating them.

**Working constraints.** Batched questions with a recommended answer per decision, then settle → document. No marketing phrasing in docs. Deadlines: on-chain agent registration **before Jun 22**; DoraHacks submission (both tracks) **by Jun 21**; live trading **Jun 22–28**. Settled product decisions (name, user-facing labels, theme, layout) are in Frontend §10.

## 0. Decisions Log (2026-06-11 → 2026-06-18)

| #   | Decision                                                  | Detail                                                                                                                                                                                                                                                                                                                                                                                      |
| --- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | **Daily drawdown breach (live)**                          | Live trading locks until the next UTC day. The agent keeps running in paper mode during the lockout ("self-practice"), so the loop, journal, and track record never stop.                                                                                                                                                                                                                   |
| D2  | **Max drawdown breach (live)**                            | Agent demotes itself to paper trading and stays there. It only goes live again after the user reviews its paper results and manually approves re-promotion.                                                                                                                                                                                                                                 |
| D3  | **Promotion: manual default, auto stubbed**               | Promotion mode is a per-agent config field (`manual \| auto`). `manual` is the default and the only mode wired for the hackathon: the evaluation marks a config ELIGIBLE and the user flips it to live on purpose. `auto` exists as a flag, default OFF, left as a stub — the architecture supports it but it is not built.                    |
| D4  | **Profitability criterion: resolved**                     | An agent is ELIGIBLE when it has (a) positive expectancy after fees, (b) at least the trade floor of closed trades, and (c) no max-drawdown breach, over its evaluation window. The window extends if the trade floor is not met by the end. No fixed profit-% target. See §4 Evaluation Config and §3.4 Risk Engine.                                                                      |
| D5  | **Capital: flexible, capital-agnostic**                   | The app accepts any capital and makes **no account-size assumptions**. Risk controls scale through configuration (drawdown %, trade floor, position-size %, per-trade cap), never through a built-in size threshold. Evaluation criteria are not tuned to make any size pass — an account that stalls before eligibility is the honest signal its capital is too low for its own cost structure, not a reason to weaken the criterion. See §4.1.                                                   |
| D6  | **Journal LLM: Featherless AI**                           | Already subscribed, OpenAI-compatible, open models are sufficient for journal prose. AISA.one credits stay reserved (see D7 note) — its credits are API-key-billed, so spending them does **not** count as x402 usage.                                                                                                                                                                      |
| D7  | **x402: yes, minimal**                                    | One real x402-gated data call per trading cycle, paid from the agent wallet via TWAK's native x402, logged in the journal. Claims the 10 x402 points on the TWAK prize without becoming a project of its own.                                                                                                                                                                               |
| D8  | **Live capital: superseded by D5**                        | The original ~$10 constraint is removed. See D5.                                                                                                                                                                                                                                                                                                                                            |
| D10 | **Future, not now: agent fleet**                          | Running several agents with the same evaluation methodology but different strategies/identities is a good extension but too complex for the hackathon. Parked in §10.                                                                                                                                                                                                                       |
| D11 | **Reframe: not a "prop-firm agent"**                      | Name is **Halyrd** (halyrd.xyz). The prop-firm parallel is mentioned once, subtly, then dropped — the stigma of selling prop-firm challenges isn't the story. Same mechanics, neutral framing.                                                                                                                                                                                     |
| D13 | **Strategy is deferred, not pre-picked**                  | Mean-reversion is only the *leading hypothesis*. The actual strategy + parameters are selected **post-MVP**, as separate work from the build (D19) — no strategy assumptions are baked into the agent. (Backtest evidence is kept out of these docs; it lives with the strategy work for later.)                                                                                                                                                         |
| D14 | **Phase 1 = forward testing, not a gate**                 | Phase 1 is forward testing (the chosen strategy on *live* data with *simulated* execution). It is the **default** mode and the safe one, **not a hard gate** — the user can switch to live at any time, evaluation passed or not. The evaluation produces evidence + an "eligible" signal; it doesn't lock the door.                                                                        |
| D15 | **Auto-promotion: flag exists, OFF, not built**           | Folded into D3. Auto-promotion is a configurable flag (default off, stubbed). The "Promotion Ceremony" demo moment stays deprioritized while manual is the only wired path.                                                                                                                                                                                                                 |
| D20 | **Evaluation presets: spot only for now**                 | Spot presets are the only ones defined/wired for the hackathon. Futures would need its own presets (leverage cap, tighter drawdowns, funding as a PnL line) when the futures executor is built — **not defined now.** The profitability *definition* is identical across modes; only the thresholds would differ. See §4 Evaluation Config.                              |
| D16 | **Strategy Versions: keep it minimal**                    | A sequential, per-agent **version history**: version each config, record the track record of whichever one is running, list the versions tried. **No** parallel candidate running / comparison (that's the parked fleet idea, D10). It's an auditable selection record, not a learning loop.                                                                                                                             |
| D17 | **Backend language: Python**                              | The `bnbagent` SDK (ERC-8004 identity + x402 signing) is Python-only and central to two prizes; the backtest ecosystem is Python; we already have a Python base. Dashboard stays React/TS, talking to the agent over a JSON HTTP/WS API (no runtime type-sharing — generate TS types from the API schema). |
| D18 | **Fresh repo, no code seed**                              | Start a **fresh repo with clean git history** and build the backend from scratch to this architecture — **no external code seed.** The module list (§7) is small and well-specified enough to write directly, and a clean slate avoids inheriting another repo's assumptions, history, and risk. |
| D19 | **Defer the trading engine**                              | Build the whole backend around a **pluggable `SignalEngine`** with a placeholder stub (random/heuristic). Real strategy selection (D13) is separate, parallel work — the backend does **not** wait on a profitable strategy. Solid infrastructure is not the same as a profitable edge, so we de-risk the buildable parts first.        |
| D21 | **Slice-first; ship the core app before complimentary surfaces** | Stand up one end-to-end slice (paper loop → API → dashboard equity curve), then deepen — don't serialize backend-then-frontend. The core trading app comes first; the public landing/`docs`/`roadmap` pages and frontend polish are complimentary, built after the app works. No fixed calendar plan tracked in these docs — see §7 for dependency order. |
| D22 | **openspec: one change proposal per slice; Opus plans / Kimi executes** | Opus authors openspec change proposals from the settled design docs; Kimi 2.7 implements `tasks.md` (checklist altitude, acceptance = named tests green); the spec stays the contract. **Per slice, not per module.** No doc duplication: the API surface ([[API & DSL Reference]] §4) and the §3.12 metrics contract seed `openspec/specs/`; proposals link to doc sections. See §7. |

---

## 1. Concept

The agent has two modes that run the same code:

- **Phase 1 — Forward testing (paper), the default:** the agent trades a simulated account against **live** CMC data. Same code, same rules, mocked execution. This is forward testing — the chosen strategy on real-time data it can't see ahead of, with simulated fills. It accumulates an evaluation track record (criteria per D4). **It is not a gate:** the user can flip to live whenever they want (D14); the evaluation just produces evidence and an "eligible" signal.
- **Phase 2 — Live:** the user manually switches it to live (D3/D15). TWAK guardrails turn on and it trades real capital on BSC mainnet (any size — capital-agnostic, D5).
- **Demotion:** a soft-limit breach live sends it back to paper (daily breach → live paused until next UTC day, **agent keeps paper-trading during the lockout** — dashboard shows a `PAPER` badge so the live/paper context is never ambiguous; max breach → paper until the user approves re-promotion). Hard limits can never be breached because TWAK refuses to sign.

**Hackathon mapping:** build window (Jun 3–21) = forward-testing phase, live trading week (Jun 22–28) = live phase. The competition's own DQ rule (>30% drawdown) is exactly the kind of rule the Risk Engine enforces — the agent is purpose-built around the scoring function.

**Strategy:** deferred behind a pluggable `SignalEngine` stub (D19) — not pre-picked, no assumptions baked into the build. Leading hypothesis (to validate post-MVP): **spot** mean-reversion (buy low / sell high) on 3–5 liquid eligible tokens vs USDT, ~1–2 trades/day, max size per trade, fee-aware filter. Sitting in stables between trades doubles as drawdown protection (see §0).

### Market mode (spot now, futures-ready)

Every `StrategyConfig` and `Executor` carries **`market_mode: spot | futures`**. **Spot is the only mode built for the hackathon** — long-only (buy with USDT, exit to USDT), PancakeSwap + TWAK on BSC. Futures (perps: long *and* short, funding as a PnL line, a separate executor) is a deliberate **future lane**: the `market_mode` field and the `MARKET_MODE_MISMATCH` guard exist so a futures strategy can never attach to the spot executor — but **no futures code is built now, and we don't design for it.**

**Hackathon default:** `market_mode = spot`. On spot, `SignalEngine` expresses bearish intent as *stand aside* / *exit to USDT*; explicit `SHORT` is futures-only.

---

## 2. Components

> **The key design move:** `PaperExecutor` and `LiveExecutor` implement the **same interface**. The brain, signal engine, and Risk Engine literally cannot tell which mode they're in. That's what makes the evaluation honest — switching to live changes one wiring line, nothing else.

### 3.1 Market Data Layer — CMC Agent Hub
- **Source:** CMC MCP server (already connected: `cmc-skill-hub`).
- **Pulls per cycle:** spot prices + OHLCV for the watchlist, Fear & Greed index, funding rates (market conditions context), optional social sentiment. One of these calls per cycle is the x402-gated call (D7).
- **Derived indicators (computed locally):** short-term mean (e.g. 24h SMA), deviation bands, RSI(14).
- **Watchlist:** a backend script ranks the 149 eligible tokens by liquidity (vs **USDT**) and surfaces the top ~7; the user picks how many to trade (any 3–5), defaulting to the **top-N (default 4) of the ranking** so the spawn flow has a one-click happy path — **no hardcoded symbol list or named presets**. Same watchlist drives forward-test and live (D14's honesty rule). The choice is part of the versioned config (§3.11) and must re-sync the TWAK allowlist (§3.5, ⊇ invariant); the QuoteVerifier's fee tier is resolved per selected token at selection time, not hardcoded.

### 3.2 Signal Engine — mean reversion with a market conditions filter

**Market mode:** spot (`longonly` for backtest). Signals are `BUY`, `SELL` (exit to USDT), or `HOLD` — not `SHORT`. Bearish filter output = stand aside / flatten, not short.

- **Entry:** price ≥ X% below short-term mean **and** RSI oversold **and** Fear & Greed in fear zone → buy signal.
- **Exit:** price reverts to mean / upper band, or RSI overbought → sell back to USDT.
- **Market conditions filter:** extreme greed or a strong one-way trend (funding rates blowing out) → stand aside; mean reversion loses money when price keeps running instead of reverting.
- **Tunables (selected post-MVP via backtest, then refined by forward testing — not gut):** band width, RSI thresholds, position size %, max concurrent positions. The exact entry/exit rules above are the leading hypothesis; strategy selection (D13/D19) confirms or replaces them. The whole agent runs against a stub until then.

### 3.3 Fee Filter
Before any signal reaches the Risk Engine: `expected_reversion_gain > 2–3 × (swap fee + gas + slippage estimate)`. Because cost has a fixed floor per trade (gas), the filter **scales with the account** rather than assuming a size — it admits more trades as capital grows and fewer as it shrinks. At competition-scale capital this naturally yields roughly the comp's ≥1 trade/day. Skipped trades get a journal entry ("edge too small vs cost").

### 3.4 Risk Engine — the risk desk

The Risk Engine is the always-on policy layer. It runs identically in paper and live mode; it decides whether a trade *fits the plan*. It is the smart-but-fallible layer — the TWAK guardrails in §3.5 are the dumb-but-unfallible backstop. The two are independent by design.

It enforces the agent's EvaluationConfig (§4) and emits a journal event naming the rule whenever it blocks or breaches. It evaluates **before** every trade (pre-trade check: "would this order risk breaching a rule?") and **after** every hourly equity snapshot.

| Rule | What it does | Paper breach | Live breach |
|---|---|---|---|
| **Max drawdown** | Hard risk ceiling | Logs; marks this config run as failed; agent keeps practising on paper | Flatten to USDT, demote to paper; live again only after user reviews and re-approves (D2) |
| **Daily drawdown** | Per-UTC-day risk leash | Logs; keeps trading | Lock live until next UTC day; agent keeps paper-trading during the lockout, badged `PAPER` (D1) |
| **Max consecutive losses** | Streak circuit-breaker | Stand aside — pause new entries for a cooldown, re-check regime, then resume | Same: stand aside, then resume |
| **Profitability / eligibility criterion** | Defines the ELIGIBLE signal — not a per-trade veto | Gates ELIGIBLE — see §4 | n/a (already live) |

**Why there's no consistency rule.** A "no single day > 50% of profit" rule would guard against high-frequency or variable-sizing strategies where one outsized day flatters a record. A low-frequency, near-max-size mean-reversion agent cannot structurally produce that pattern, so the rule isn't needed here. It's a candidate to add only if a future strategy uses variable sizing or high frequency — not capital-dependent, so a larger account alone doesn't bring it back.

**Why stand-aside, not size-down, on losing streaks.** When costs are a meaningful fraction of trade size, shrinking position size makes the next trade *more* cost-dominated — smaller position, same fixed gas, worse cost-to-edge ratio — digging the hole deeper when you are already losing. Stand-aside costs nothing and breaks the bad-regime streak. Mean reversion is prone to bleeding in sustained trends — exactly the failure the stand-aside exists to interrupt. Size-down suits a continuous high-edge strategy; this is not one.

**Profitability and eligibility criterion (resolves D4).** An agent becomes **ELIGIBLE** when, over its evaluation window, it has: (a) positive expectancy after fees, (b) at least the minimum trade floor of closed trades, and (c) no max-drawdown breach during the window. The trade floor is not an arbitrary hurdle — it is the sample size below which expectancy is noise. Below it the agent stays "Evaluating — not enough trades yet" regardless of how good the few trades look. If the window elapses with positive expectancy but too few trades, the window extends until the floor is met. An account that stalls here is signalling its capital is too low for its own cost structure — not a reason to weaken the criterion.

The Risk Engine's pre-trade rejection is the **`risk_veto`** domain event: it is journaled, recorded under `risk/blocks` (`layer: policy`), pushed live over WebSocket (`risk_veto`), and returned as the `RISK_VETO` error code when a user action triggers it. It is the policy counterpart to TWAK's physics-layer `twak_block`.

**Min activity — conditional only.** There is no forced rebalance. If the fee filter blocks all trades for 24 hours, the agent logs a skip entry and accepts that outcome. Forcing a known fee-negative trade to satisfy an activity rule is a worse outcome than a logged idle day. The competition's ≥1 trade/day requirement is the user's concern (sized via their capital and config), addressed by trades clearing the fee filter naturally — never by overriding it.

### 3.5 Execution Layer

**Spot executor (hackathon):** PancakeSwap-verified swaps via TWAK. **Futures executor:** deferred — separate interface implementing the same `Executor` contract but for perps (long/short, margin, funding); not interchangeable with spot wiring.

```
interface Executor {
  market_mode: "spot" | "futures"
  quote(pair, side, amount)      // expected price + slippage + fees (+ funding if futures)
  execute(order): Fill           // spot: TWAK swap · futures: perps venue (post-hackathon)
  portfolio(): Balances
}
```

#### Quote verifier (spot)
Standalone `QuoteVerifier` collaborator both executors call — verifies the executable BSC price via **TWAK's own routed quote** (`twak swap … --quote-only`, best-execution across v2/v3/stable), so paper and live price off the **identical source** and cannot drift. Cross-checks against CMC mid (`max_quote_divergence_bps`) and quote freshness (`max_block_age_s`); on failure the agent **skips and journals** — never falls back to CMC mid. PaperExecutor fills on the verified quote × pessimistic `slippage_bps`, plus route fee + real gas. A direct PancakeSwap **QuoterV2** `eth_call` (`0xB048…25997`) / Smart Router (`0x13f4…68Dd4`) is an **optional post-hackathon cross-check**, not the source of truth. Full pipeline, config, and fill model: [[API & DSL Reference]] §1.

- **PaperExecutor (spot):** fills at the verified quote minus pessimistic slippage + fee model. Long-only: rejects `SHORT` orders. Persists a virtual spot portfolio.
- **LiveExecutor (TWAK, spot):** swap via Trust Wallet Agent Kit with **local signing** — keys never leave the machine. TWAK-level guardrails (defense in depth, *independent* of the Risk Engine):
  - token **allowlist** — defaults to the watchlist; **runtime-editable** via a guarded settings action (no restart), persisted as a versioned config change + journal/audit entry. Widening it re-configures the TWAK signer (BNBAgent `extend(domain_allowlist=…)`). **Invariant: the allowlist must always be a superset of the active watchlist** — you can't trade a token the signer won't sign.
  - **per-trade cap** + **daily volume cap**
  - **slippage protection** on every swap
  - kill switch: revoke the agent's session → it can't sign anything
#### Why two layers, and why they're separate

The Risk Engine and the TWAK guardrails answer two different questions and fail in two different ways. They are deliberately independent.

- **Risk Engine = policy / "*should* we?"** Lives in our application code. It knows strategy intent, equity history, drawdown, consistency, profitability criteria. It is smart but **fallible** — it's code written under deadline, it depends on correct state, and a bug or a bad config could let a trade through it shouldn't. It decides whether a trade *fits the plan*.
- **TWAK guardrails = physics / "*can* we?"** Live in the signing layer, outside our code — allowlist, per-trade and daily caps, slippage bounds, kill switch, configured once on the Trust Wallet signer. They are dumb but **unfallible from our code's perspective**: even if the whole agent is compromised or hallucinating and tries to send the full balance to a random address, **TWAK refuses to sign it.** They decide whether a transaction is *physically permitted to exist*.

The point of having both is **defense in depth**: the Risk Engine is the intelligent first filter that catches ~all bad trades with full context; TWAK is the crude backstop that holds **even if our own code is wrong**. If there were only one layer and it had a bug, money moves. With two independent layers, a logic error in the policy can't translate into a transaction the physics layer wouldn't allow.

One-line pitch: **the Risk Engine decides what's smart; TWAK decides what's possible.** A hallucinating LLM can't cross either line — and a bug in our own code can't cross the second one. The two-layer risk panel (§6) makes both layers — and what each has actually blocked — visible.

### 3.6 Promotion Controller
- Watches evaluation state: profitability criteria met (D4) + zero hard breaches + min N days traded → marks config **ELIGIBLE** (a signal only; nothing happens automatically).
- Promotion is **manual only** for the hackathon (D3/D15): the user flips it — swaps `PaperExecutor` → `LiveExecutor`, registers for the competition (`twak compete register` / `competition_register` MCP action), records the **promotion event** (first real signed tx) as a dashboard milestone.
- **Auto-promotion** is a config flag, **default off, left as a stub** — not coded for the hackathon. Architecture leaves room for it; nothing depends on it.
- Live demotion (automatic): daily-DD breach → flatten + **live paused until next UTC day, agent keeps paper-trading during the lockout (badged `PAPER`)** — this also seeds data for a possible future self-improvement loop (deferred, like futures: not built now); max-DD breach → flatten + demote to paper until the user approves re-promotion. Both write a journal entry naming the rule that fired.

### 3.7 Agent Brain & Scheduler
Cron-style loop (every 15–30 min): pull data → compute signals → risk check → execute/skip → snapshot equity → write journal.

The LLM's role is deliberately **narrow**: interpret market conditions, write the human-readable reasoning, and propose (never enforce) parameter nudges. All money-touching decisions are deterministic code. This is a *feature* of the pitch: "the LLM advises, the rules decide."

**Persistence.** SQLite stores trades, hourly equity snapshots, the state machine (PAPER → ELIGIBLE → LIVE → DEMOTED), journal entries, and config versions (every parameter set has a version ID + its own track record — see §3.11).

### 3.9 Dashboard
The dashboard is a separate frontend application. This backend exposes a JSON HTTP + WebSocket API (OpenAPI → generated TS types — no runtime type-sharing, per D17). All screen designs, user flows, status models, and UX behaviour live in **[[Halyrd — Frontend]]**; they are not duplicated here.

### 3.10 Identity — BNB AI Agent SDK (ERC-8004)
- Register the agent's on-chain identity on **BSC testnet** (gas-free via MegaFuel paymaster) with `bnbagent` (Python one-shot script).
- Agent profile URI links to the dashboard + track record → "an auditable, identifiable agent with a verifiable evaluation history."
- Trading itself runs on **mainnet** (competition contract + real prices). Best of both — claims the **Best Use of BNB AI Agent SDK** angle for free.

### 3.11 Strategy Versions (version history — minimal, D16)
Each distinct set of strategy parameters (band width, RSI thresholds, position size %, tokens, etc.) — bundled with its EvaluationConfig — gets a **version ID**. When you change parameters, the old version is retired and a new one starts; while a version runs it accumulates its own track record (trades, equity curve, drawdowns, breaches, eligibility). The dashboard shows the **version history**: which versions were tried, which were retired (and why), and which one is currently running / was promoted to live — an auditable "selection by evidence" trail.

**Scope is deliberately small (D16):**
- **In:** version every config; record the track record of whichever version is *currently* running; show the history of versions tried, sequentially, per agent.
- **Out:** running multiple versions in parallel and comparing them live — that's the parked agent-fleet idea (D10).

### 3.12 Backtest sessions & metrics contract

The in-app builder (UC-F2, Frontend §4.8) persists every backtest run as a **session** — a trimmed session-first model. There are exactly **two** session types — no significance/Monte-Carlo/optimization session tables:

- **`BacktestSession`** — a research run: `id`, `status`, the `StrategySpec` that produced it, a `metrics` JSON (the report card), a `state` JSON (where the user was in the wizard), `title`, `description`, `created_at`. Addressable internally by `id` (feeds the version history); **no deep-link route**.
- **`EvaluationRun`** — the agent's live paper/live record (§3.11 / [[API & DSL Reference]] §2), already present.

**Job lifecycle (trimmed to what a sub-minute job needs).** A backtest is a sub-minute vectorized run, so: **`queued → running → finished | failed`**. No `stopped/cancelled/terminated` (no cancel button for a sub-minute job). `POST /backtests` returns `202 {id}`; progress streams over WebSocket (`backtest_progress` / `backtest_done`). On `failed`, the session stores an error + short trace. *How* failures are surfaced in the UI (shared error/demotion card vs separate, dev-only tracebacks vs user-visible) is **not yet decided** — left open.

**Metrics contract — one canonical shape, two consumers.** The same `Metrics` object drives **both** the backtest report card and the live dashboard KPI strip, so hypothetical and real are held to the identical yardstick (reinforces the honesty story). Fields: `net_return_pct`, `max_drawdown_pct`, `expectancy`, `trades_per_day`, `win_rate`, `ratio_avg_win_loss` (`ret_dd`), plus an **in-sample / OOS** pair and the **regime split**. `trades_per_day` is a *displayed* metric, not a UI gate — the app is **capital-agnostic** (no $-level gating in the product; the comp's activity rule is the user's concern, not a built-in block).

---

## 4. Evaluation Config

Every agent carries its own EvaluationConfig, versioned alongside its strategy config and feeding the version history (§3.11). It holds the risk thresholds and eligibility settings the Risk Engine (§3.4) enforces.

### 4.1 How values are presented to the user

When spawning an agent the user picks a preset — Conservative, Balanced, or Aggressive — or goes Custom. Each preset is internally coherent: the numbers are designed to work together. A novice picking sliders independently can accidentally set a daily cap looser than the max cap, or a trade floor so low that eligibility is meaningless; presets prevent that.

**Balanced is the default** when an agent is spawned, because its values match the architecture defaults documented elsewhere in this file.

Custom exposes every field with a one-line rationale shown inline as helper text, plus a sanity check that warns on incoherent combinations (e.g. daily drawdown ≥ max drawdown; trade floor below the noise threshold).

**Capital-agnostic — no account-size warnings or recommendations (D5).** The product makes no claim about how much capital you should bring. If costs are large relative to trade size the agent simply trades less often (the fee filter, §3.3) — a behavior that scales with the account, not advice the UI gives.

**Constant across every preset and both market modes:** the profitability *definition* never changes — positive expectancy after fees, over the window, gated by the trade floor, with no max-DD breach. Presets move the thresholds; they never redefine what profitable means. A constant definition is what makes track records comparable across agents and meaningful on-chain.

### 4.2 Spot presets (the only ones for the hackathon — D20)

Spot is long-only and sits in stables between trades, so drawdown is naturally contained. The thresholds are about discipline and sample size, not leverage.

| Field | Conservative | Balanced (default) | Aggressive | What the field means |
|---|---|---|---|---|
| Max drawdown | 15% | 20% | 25% | Hard ceiling; breach demotes to paper |
| Daily drawdown | 5% | 8% | 12% | Per-UTC-day leash; breach locks live till next UTC day |
| Evaluation window | 14 days | 7 days | 5 days | Minimum proving period; extends if trade floor unmet |
| Trade floor | 15 | 10 | 8 | Min closed trades for expectancy to be statistically trustworthy |
| Max consecutive losses | 3 | 4 | 5 | Stand-aside trigger |

One-line rationale per preset — Conservative: "prove it slowly, fail safe." Balanced: "the honest middle." Aggressive: "reach live faster, accept shakier evidence and more risk."

**Hackathon seed override (live window):** the seeded agent runs `max_drawdown_pct=30` — more headroom than Balanced's 20 — for the competition. 30% is the *example* DQ threshold in the brief; confirm the actual DQ line and keep the operative ceiling a margin below it (a cap *at* the DQ line gives zero margin: your halt and disqualification trigger together).

*Futures would need its own preset table (leverage cap, tighter drawdowns, funding awareness) when that executor is built — out of scope now (D20). The profitability definition stays identical across modes; only thresholds would change.*

---

## 5. Tech Stack

| Layer       | Choice                                              | Why                                                                     |
| ----------- | --------------------------------------------------- | ----------------------------------------------------------------------- |
| Agent core  | **Python (FastAPI + asyncio)** (D17)                | `bnbagent` SDK (identity + x402) is Python-only; mature Python backtest ecosystem; fresh build (D18). Serves the dashboard over HTTP/WS |
| Execution   | Trust Wallet Agent Kit (MCP or REST)                | Local signing, guardrails, competition registration built in            |
| Market data | CMC Agent Hub MCP                                   | Already connected in this vault                                         |
| LLM         | Featherless AI (journal + market commentary only)   | Already subscribed; OpenAI-compatible; money path is deterministic (D6) |
| Dashboard   | TanStack Start + React + Tailwind + Zustand + Recharts | Rewynd-style analytics DNA; see [[Halyrd — Frontend]]; HTTP/WS to Python API (TS types from OpenAPI, D17) |
| Storage     | SQLite                                              | Trades, snapshots, journal, config versions                            |
| Identity    | `bnbagent` Python SDK, BSC testnet                  | Gas-free ERC-8004 registration                                          |

> **Backend build plan:** the module list and build sequence are in §7 (Build Order); the `SignalEngine`, `Executor`, and `QuoteVerifier` interfaces are in [[API & DSL Reference]]. Strategy/trading-engine design is deferred (D19) behind a pluggable `SignalEngine` stub.

---

## 6. Cool Features (demo ammo)

1. **Two-layer risk visual (the headline risk demo):** side-by-side panel — "Policy (Risk Engine)" vs "Physics (TWAK guardrails)" — showing each layer's caps and **what each has actually blocked** during normal operation. No sandbox needed: set a tight daily-DD or per-trade cap and the agent produces real `risk_veto` / `twak_block` events the panel surfaces. The journal logs each in plain English ("Trade blocked: would breach daily drawdown limit").
2. **Explain-Every-Trade journal:** every action *and inaction* gets a plain-English line ("Skipped CAKE entry: expected edge 0.4% < 3× cost 0.6%"). Judges can read the agent's mind.
3. **Strategy Versions (§3.11):** each parameter set is a versioned candidate with its own track record — the dashboard shows which versions were retired and which one is running / was promoted. An auditable "selection by evidence" record, not a learning loop.
4. **Promotion event marker (deprioritized — D15):** when the user manually flips to live, the badge moves PAPER → LIVE and the first real signed BSC tx hash appears, linked to bsctrace. Nice-to-have, not a priority while promotion is manual-only.
5. **Hourly heartbeat:** equity snapshots aligned to the competition's hour-by-hour scoring, so the dashboard mirrors exactly how judges will measure you.
6. **Demotion drama:** if the live agent stumbles, it doesn't blow up — it self-demotes to paper and the journal explains why. Resilience as a feature.
7. **Kill switch:** one click revokes the TWAK session. Self-custody answer to "what if it goes rogue?" — it physically can't sign anymore.
8. **On-chain identity card:** ERC-8004 profile rendered in the dashboard — agent name, ID token, link to its verifiable track record.

---

## 7. Build Order (vertical-slice-first, strategy deferred — D19/D21)

Don't serialize backend-then-frontend: stand up one end-to-end slice (paper loop → API → dashboard equity curve), then deepen. The agent is built around a pluggable `SignalEngine` **stub** (D19), so nothing waits on a profitable strategy; the chosen strategy (D13, selected post-MVP) drops into the stub later. Driven via openspec, one change proposal per slice (D22). Dependency order, not a calendar:

1. **Spine (Change #1):** `store` (SQLite) + price-aware `portfolio` → `risk_engine` + `fee_filter` → stub `SignalEngine` → paper loop (`main`) → minimal FastAPI/WS → dashboard equity curve + journal + KPI strip (§3.12). **Acceptance:** agent paper-trades headless; API serves `equity/trades/journal`; dashboard renders the curve; the Risk Engine emits a `risk_veto` (and surfaces it on API/WS) when a proposed order would breach a rule — the **policy layer working end to end**.
2. **Identity (Change #2a):** ERC-8004 testnet registration (one-shot `bnbagent` script). Gates competition entry; independent of everything else.
3. **Live execution (Change #2b):** LiveExecutor via TWAK + independent guardrail layer + kill switch (**completes the two-layer defense — physics-layer `twak_block` now real**) + one x402 call; journal (Featherless).
4. **Dashboard build-out (Change #3)** and **Track 2 CMC skill (Change #4)** — parallel lanes.

**Deprioritized until the core app ships:** futures executor/presets (D20), auto-promotion (D3/D15 stub), in-app backtest builder + `BacktestSession`/`EvaluationRun` wizard (§3.12), Strategy Versions UI beyond a static list, multi-version comparison (D10), and the public landing/`docs`/`roadmap` pages (complimentary, not core).

---

## 8. Prize Coverage

| Prize                                  | How this build claims it                                                                                                                                |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Track 1 placement**                  | Survives the trading week by design; % return scoring; drawdown rules guarantee no DQ. Capital-agnostic (see §4/§5).                                     |
| **Track 2 — CMC Strategy Skill ($6k)** | The portable CMC Skill that authors backtestable `StrategySpec`s — same skill that drives the in-app builder. Dual-track, one skill, two surfaces. See [[Track 2 — CMC Strategy Skill]] |
| **Best Use of TWAK ($2k)**             | TWAK as sole execution layer (30) · clean local signing end-to-end (25) · autonomous mode inside guardrails (20) · demo shows full loop + tx hashes (5) |
| **Best Use of Agent Hub ($2k)**        | CMC data drives market conditions, signals, and sentiment — the entire "analyst" side                                                                   |
| **Best Use of BNB AI Agent SDK ($2k)** | ERC-8004 on-chain agent identity (gas-free, testnet) linked to a verifiable track record                                                                |


---

## 9. Risks & Mitigations

- **Chosen strategy underperforms in a trending week** → market conditions filter stands aside in trends; consistency > heroics (others will blow up; survivors rank). Strategy selection (post-MVP, D13) is the first line of defense — a strategy that can't survive choppy *and* trending stretches doesn't get built.
- **Paper→live gap (slippage/fees)** → pessimistic paper fill model; live caps sized so worst-case slippage can't breach rules.
- **Capital too low for its own cost structure** → the agent trades rarely and may stall before eligibility. This is correct, capital-agnostic behaviour (§3.3), not a bug — the product makes no size recommendation. The remedy is the user's capital/config choice, never loosening the fee filter.
- **x402 call (D7)** → committed, minimal scope: one x402-gated data call per cycle paid from the agent wallet via TWAK's native x402, logged in the journal ("paid $0.001 for funding-rate snapshot"). Note: AISA.one credits are API-key-billed and do not count as x402 usage.
- **LLM flakiness** → LLM never touches the money path; worst case the journal gets boring, trades continue.

---

## 10. Parked

1. **AISA.one credits — parked, not used in the MVP.** Held in reserve for post-MVP one-off heavier analyses (premium model access via API) or as a secondary data source. Never on the money path; not x402 (credits are API-key-billed, so they don't count toward x402 usage — D6/D7).

---

## 11. Future Extensions (explicitly not in the hackathon build)

- **Agent fleet (D10):** run several agents under the same evaluation methodology, each with its own strategy and on-chain identity (ERC-8004 makes the identity part nearly free). The Promotion Controller becomes a desk manager promoting whichever candidate earns it. Parked because the multi-agent orchestration and per-agent state isolation add real complexity.

---

# Reference Appendix

*Machine detail for implementers. Not needed for design decisions — the body of this document is the source of truth.*

## EvaluationConfig schema

```yaml
EvaluationConfig:
  market_mode: spot              # spot | futures (futures presets deferred — D20)
  preset: balanced               # conservative | balanced | aggressive | custom

  max_drawdown_pct: 30.0         # hackathon live-window ceiling (Balanced base = 20; raised for live week — keep a margin under the DQ line)
  daily_drawdown_pct: 8.0
  max_consecutive_losses: 4      # stand-aside trigger

  eval_window_days: 7            # extends if trade_floor unmet
  trade_floor: 10                # min closed trades for expectancy to be trustworthy

  # Profitability definition is fixed; presets only move the thresholds above.
  # ELIGIBLE = positive_expectancy_after_fees AND trade_floor_met AND no_max_dd_breach

  promotion_mode: manual         # manual | auto  (auto = STUB, OFF, not wired)

  # Futures-only fields (deferred — not wired for hackathon):
  max_leverage: null             # e.g. 3 when market_mode = futures
  funding_cost_aware: false

  version_id: <uuid>
  created_at: <timestamp>
```

## §API Surface

Flat single-agent paths (the one hackathon agent is implicit — no `/agents/{id}` or `/agents/current` prefix). Push (WS) for live data; REST for load, history, and actions. TS types generated from the OpenAPI schema, no runtime type-sharing (D17). Multi-agent fleet routing is parked post-hackathon (D10).

**Full request/response shapes, WS event payloads, and error codes live in [[API & DSL Reference]] §4 — the single source, not duplicated here.** Endpoint index for orientation:

- **Agent:** `GET /agent` (identity/status). `PATCH /config` deferred to Change #3; `POST /agents` (fleet spawn) is post-hackathon.
- **Read:** `/evaluation` · `/equity` · `/trades` · `/journal` · `/risk/objectives` · `/risk/blocks` · `/config/versions` · `/agent/identity`
- **Actions:** `POST /promote` · `/demote` · `/kill-switch`
- **Research:** `GET /indicators` · `POST /backtests` · `GET /backtests/{id}`
- **Live stream:** `WS /ws`
