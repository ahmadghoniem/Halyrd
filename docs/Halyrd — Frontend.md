# Halyrd — Frontend

> **Scope:** UI, UX, user flows, use cases, and hackathon MVP screen behavior.
> **Backend & build plan:** [[Halyrd — Architecture]] (build order §7) · **API & DSL:** [[API & DSL Reference]]
> **Visual design tokens:** [[references/DESIGN|Rewynd design system]]

---

## 0. Purpose

This doc is the single place for **how the app looks and behaves**. The backend doc owns the agent loop, Risk Engine, and API; this doc owns everything the user sees and does.

**Stack (locked):**

| Layer     | Choice                                           |
| --------- | ------------------------------------------------ |
| Framework | **TanStack Start** + React                       |
| State     | **Zustand**                                      |
| Charts    | **Recharts**                                     |
| Styling   | **Tailwind CSS**                                 |
| API types | Generated from backend OpenAPI — no Node backend |
| icons     | tabler react icons                               |

**Not using:** Next.js, Node.js runtime for the agent.

**Visual lineage:** Rewynd-style analytics dashboard ([[references/DESIGN|Rewynd design system]]) — equity curve, objective progress bars, journal, challenge-style evaluation tracking. Adapted for a **live autonomous agent** (not FxReplay replay).

---

## 1. Users & use cases

### Primary user (hackathon + personal)

Operator of one or more trading agents: watches forward-test track record, decides when to promote to live, can demote or kill-switch.

| ID    | Use case                   | Goal                                                                            |
| ----- | -------------------------- | ------------------------------------------------------------------------------- |
| UC-1  | **Monitor forward test**   | See paper equity curve, drawdown headroom, evaluation progress while agent runs |
| UC-2  | **Read agent reasoning**   | Understand every trade *and skip* via journal                                   |
| UC-3  | **Review eligibility**     | Know when Risk Engine marks config ELIGIBLE (manual promotion still required)   |
| UC-4  | **Promote to live**        | Explicit flip PAPER → LIVE; see first live tx milestone                         |
| UC-5  | **Handle demotion**        | Understand why agent returned to paper (daily vs max DD breach)                 |
| UC-6  | **Kill switch**            | Revoke TWAK session — agent cannot sign                                         |
| UC-7  | **Inspect two-layer risk** | See Risk Engine vetoes vs TWAK guardrail blocks side by side                    |
| UC-8  | **Strategy Versions**      | View versioned configs tried, retired, currently running                        |
| UC-9  | **On-chain identity**      | View ERC-8004 card (testnet) linked to track record                             |
|       |                            |                                                                                 |

### Builder & fleet (promoted to MVP — "builder real, rest pragmatic")

| ID    | Use case | MVP depth |
| ----- | -------- | --------- |
| UC-F1 | Spawn new agent on demand | Real, single-machine (not N isolated live wallets) |
| UC-F2 | Create strategy via LLM → backtest → attach to agent | **Fully real — the headline** (§4.8) |
| UC-F3 | Fleet view: multiple agents, comparison | Real but read-only; single live agent at a time |
| UC-F4 | Choose **spot vs futures** at step 1 of the builder | Spot live-wired; Perps greyed "coming soon"; choice made early so no mismatch-error path |

Two builder entry paths: **Generate** (NL → LLM authors a `StrategySpec`) and **Bring your own** (an experienced trader supplies a spec directly, skipping LLM generation — the improvement loop is optional for this path). Full flow + states in §4.8.

### Market mode (spot now, futures-ready UX)

The builder's **step 1** is `Spot | Futures`, with **Futures greyed "coming soon."** Choosing the mode before authoring means the spot-only constraint is set up front and a "can't short on spot" error path never has to appear. The agent card shows a `SPOT` badge; trade history shows `BUY`/`SELL`. Everything else in this doc is spot — futures wiring is out of scope (Architecture §1).

---

## 2. Agent status model (drives UX)

```mermaid
stateDiagram-v2
    [*] --> PAPER: agent starts
    PAPER --> ELIGIBLE: evaluation criteria met, no hard breach
    ELIGIBLE --> LIVE: user promotes (manual)
    LIVE --> DEMOTED: daily or max DD breach
    DEMOTED --> PAPER: auto (daily: next UTC day; max: until user re-approves)
    LIVE --> PAPER: user demotes or kill switch
    ELIGIBLE --> LIVE: user promotes without waiting (allowed per D14)
    PAPER --> LIVE: user force-promote (D14)
```

### Status badge (global header)

| Status | Color semantics | Copy hint |
|--------|-----------------|-----------|
| PAPER | Neutral / blue | "Forward testing" |
| ELIGIBLE | Green outline | "Ready for live — your call" |
| LIVE | Green solid | "Live on BSC" |
| DEMOTED | Amber / red, with a `PAPER` sub-pill | "Paper-trading — live paused, {rule} breached" (agent keeps trading on paper through the lockout, D1) |

User-facing evaluation label (not "Challenge"): **"Evaluation"** — status reads "Evaluating" (settled, §10).

---

## 3. Information architecture (MVP routes)

Routes are grouped into **three zones** that the nav keeps visually separate (strict mode separation). The hard rule: a **research backtest** result and **live** agent data never share a screen or colour language — the honesty pitch ("the agent earned this") collapses the moment a hypothetical curve sits next to a real one. The Fleet table is the only bridge, and it shows *only* real forward-test track records, never backtest numbers.

**Agent zone** (the running thing — real money, real track record):

| Route | Screen | MVP |
|-------|--------|-----|
| `/` | **Dashboard** — equity curve, status, objective bars | Yes |
| `/trades` | Trade history table | Yes |
| `/journal` | Agent journal feed | Yes |
| `/risk` | Two-layer risk desk + blocked orders log | Yes |
| `/config` | Strategy Versions + EvaluationConfig | Yes |
| `/identity` | ERC-8004 identity card | Yes (testnet) |
| `/settings` | Promotion, demote, kill switch, API health | Yes |

**Research zone** (the workshop — hypothetical until promoted):

| Route | Screen | MVP |
|-------|--------|-----|
| `/research` | **Strategy builder** — conversational LLM-suggestion flow (§4.8) | **Yes** |

**Fleet zone:**

| Route | Screen | MVP |
|-------|--------|-----|
| `/agents` | Fleet list + equity-curve compare overlay (read-only) | **Yes** |

**No deep-link routes.** Backtest sessions carry an internal id (the version history needs it) but there is no addressable `/research/backtests/{id}`, `/trades?id=`, or `/risk?event=` route — the journal/risk/trade feeds are already on-screen, so a row interaction suffices. Research is **one** zone, not split into builder + history for the hackathon; history splits off post-hackathon when there are enough runs to browse.

---

## 4. Screen specs (hackathon MVP)

### 4.1 Dashboard (`/`)

**Purpose:** At-a-glance health of the running agent.

**Layout (top → bottom):**

1. **Header bar** — platform name (TBD), status badge, phase label (Paper / Live), last heartbeat time
2. **Equity curve** (Recharts) — line chart with:
   - Phase shading: paper vs live regions
   - Promotion marker (vertical line + label when user flipped live)
   - Demotion markers if any
   - Hourly snapshots (aligns with competition scoring)
3. **Objective progress bars** — one row per active evaluation rule:
   - Profitability (D4 — tooltip: "positive expectancy after fees, over the window")
   - Daily drawdown remaining
   - Max drawdown remaining
   - Consistency (if enabled for hackathon)
   - Min trades / activity (if enabled)
4. **Quick stats row** — win rate, trade count, fees paid, return %, return/DD

**Behavior:**

- Auto-refresh via WebSocket on new snapshot; fallback poll every 60s
- Hover equity point → tooltip: time, equity, phase, drawdown from peak

### 4.2 Trade history (`/trades`)

**Columns:** time, pair, side, size, entry, exit, PnL, fees, hold duration, risk % of equity, phase (paper/live)

**Behavior:**

- Sort by time desc default
- Row expand → link to journal entry for that decision
- Filter: paper only / live only / all

### 4.3 Agent journal (`/journal`)

**Purpose:** Explain-every-trade feed (demo ammo).

**Entry types:**

- Trade executed
- Trade skipped (fee filter, risk veto, market filter)
- Risk breach / demotion
- Promotion event
- x402 data purchase log line

**Behavior:**

- Reverse chronological stream
- Plain English body (LLM-generated backend-side)
- Tag chips: `EXECUTED` `SKIPPED` `RISK` `PROMOTION` `DEMOTION`

### 4.4 Risk desk (`/risk`)

**Purpose:** Two-layer defense visualization.

**Layout:** two columns

| Policy (Risk Engine) | Physics (TWAK guardrails) |
|----------------------|----------------------------|
| Active EvaluationConfig values | Allowlist, per-trade cap, daily cap, slippage bound |
| Last N vetoes with reason | Last N TWAK blocks with reason |
| Pre-trade check status | Kill switch state |

**Behavior:**

- Live log of blocked orders (both layers) + **quote rejections** (a third skip source: QuoteVerifier divergence / stale RPC / insufficient liquidity — `quote_rejected` event). Shown in the blocked-orders log, distinct from policy vetoes and TWAK blocks.
- These populate from **real operation** — set a tight cap and the agent produces genuine `risk_veto` / `twak_block` events. (No sandbox / synthetic "breach" path — see Architecture §6.)

### 4.5 Strategy Versions (`/config`)

**Purpose:** Auditable version history of strategy + evaluation configs (D16).

**Shows:**

- Timeline of versions: ID/label, params summary, run period, outcome (retired / running / promoted)
- Current version highlighted
- Per-version mini equity sparkline (optional MVP)

**Behavior:**

- Read-only for hackathon (no parallel candidate runner)
- Link to evaluation rules applied per config

### 4.6 Identity (`/identity`)

**Purpose:** ERC-8004 on BSC testnet (D10 / §3.10).

**Shows:** agent name, token ID, profile URI, link to BSCScan, link to public track record

**Behavior:** static card after registration; placeholder until on-chain step completes

### 4.7 Settings & actions (`/settings`)

| Action | UX | Guard |
|--------|-----|-------|
| **Promote to live** | Confirm modal: "Switch to real capital on BSC" | Manual only; show ELIGIBLE state if met |
| **Force promote** | Secondary path if not ELIGIBLE (D14) | Extra warning |
| **Demote to paper** | Confirm modal | Always available in LIVE |
| **Kill switch** | Red button + type-to-confirm | Revokes TWAK session |
| **Edit watchlist & allowlist** | Type-to-confirm modal | Guarded; applied at runtime (no restart); persisted as a config version + append-only audit entry; allowlist stays ⊇ watchlist and re-signs the TWAK guardrail |
| **Register competition** | Link / button post-promotion | TWAK MCP action |

### 4.8 Strategy builder (`/research`) — UC-F2 (headline)

**Not a form — a conversational, multi-step agent flow** (a stepped flow where each step is a line with its own ✓/status, e.g. `import_candles → create_strategy → run_backtest`). Our flow is a *subset* — significance-test and optimization steps are deferred (see [[Halyrd — Architecture]] honesty pipeline). Progress is **per-step** (a candle-download bar on import, a "running N sims…" indicator on backtest), **not** one global ring.

**Steps:**

1. **`market_mode`** — Spot | Futures, chosen first. Futures greyed "coming soon" (no mismatch-error path — the choice is made before authoring, so "can't short on spot" never needs to appear).
2. **Author spec** — *Generate* (LLM writes a `StrategySpec` from the NL goal + DSL, no candles needed yet) or *Bring your own* (user supplies a spec). LLM marks ≤3 knobs tunable.
3. **Import candles** — per-step download bar. **Data limits: max 6-month window, min 15-minute candles** (keeps the in-app backtest fast/honest and bounds the OOS-slice noise problem).
4. **Backtest (in-sample)** — "running N sims…" indicator.
5. **Report card + diagnosis** — in-sample metrics, regime split. The LLM reads the **in-sample** result, names the concrete flaw, and offers **1–3 improvement suggestions**.
6. **Pick a suggestion** → new config version (version history) → re-backtest in-sample → loop step 5; or **"good enough"** → step 7.
7. **"Prove it" gate** — OOS runs **once**, LLM-blind. Report card shows OOS beside in-sample. If OOS trade count < floor → **"OOS sample too small to validate"** instead of a noisy number.
8. **Create agent** — pick EvaluationConfig preset (Balanced default) → PAPER.

**Iteration is LLM-suggestion-only — no mid-loop free-typing, and no self-tuning.** The LLM proposes options; the user picks. If a suggestion is good enough the user won't need to type a change himself; an avid trader who wants full control uses the *Bring your own* path instead.

**Suggestion card:** title · one-line rationale · the exact DSL change · the flaw it targets · a type tag (**Robustness / Frequency / Risk**) so the tradeoff is visible. Each must compile to a valid spec. Framed as a hypothesis ("this *should* cut chop losses — the backtest will confirm"), never a promise.

**OOS seal:** the LLM only ever sees in-sample; OOS is sealed on the LLM↔data boundary, so suggestions can't be fitted to it. Residual garden-of-forking-paths risk is handled by **transparency** — the version history surfaces the attempt count ("attempt 7").

**States:** empty (goal box + example chips) · generating · spec shown (+ ≤3 knobs) · backtesting · report+suggestions · oos · error. The backtest **gate is advisory, not blocking** — an explicit confirm spawns a failing strategy; the real gate is manual promote-to-live.

**Wizard state restore:** the multi-step flow is persisted (Zustand-persist + the session's server-side `state` blob) so a refresh doesn't nuke progress.

---

## 5. Key user flows

### Flow A — First open (agent already paper-running)

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Dashboard
    participant API as Python API

    U->>UI: Open /
    UI->>API: GET /agent/status
    UI->>API: WS subscribe snapshots
    API-->>UI: PAPER, equity series, objectives
    U->>UI: Scans equity + objective bars
    U->>UI: Opens /journal for reasoning
```

### Flow B — Promote to live

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Settings
    participant API as Python API

    U->>UI: Promote to live
    UI->>U: Confirm modal
    U->>UI: Confirm
    UI->>API: POST /agent/promote
    API-->>UI: LIVE + first tx hash
    UI->>U: Status badge → LIVE, promotion marker on chart
```

### Flow C — Demotion after breach

```mermaid
sequenceDiagram
    participant A as Agent loop
    participant API as Python API
    participant UI as Dashboard

    A->>API: Demotion event (daily DD)
    API-->>UI: WS demotion + journal entry
    UI->>U: Badge → DEMOTED (+ PAPER pill), alert banner with rule name
    Note over UI: Agent keeps paper-trading during lockout; live resumes next UTC day (D1)
```

---

## 6. Zustand store sketch

| Store | Holds |
|-------|-------|
| `useAgentStore` | status, phase, equity series, last heartbeat |
| `useRiskStore` | objectives, vetoes, TWAK config, blocked orders |
| `useJournalStore` | journal entries, pagination |
| `useTradesStore` | trade list, filters |
| `useConfigStore` | version history, active EvaluationConfig |
| `useUiStore` | modals, toasts, connection state |

---

## 7. API dependency (frontend view)

Full contract is defined in backend [[Halyrd — Architecture]] §API Surface (full shapes in [[API & DSL Reference]] §4).

**Canonical path:** all resources are `/agents/{id}/…`; the single hackathon agent is reachable via the alias `/agents/current/…`. Plural-from-day-one so the fleet (D10) never forces a breaking path change.

**Minimum REST:**

- `GET /agents/current` (status, phase, heartbeat)
- `GET /agents/current/equity`
- `GET /agents/current/trades`
- `GET /agents/current/journal`
- `GET /agents/current/risk/objectives`
- `GET /agents/current/risk/blocks`
- `GET /agents/current/config/versions`
- `GET /agents/current/identity`
- `POST /agents/current/promote`
- `POST /agents/current/demote`
- `POST /agents/current/kill-switch`

**Minimum WebSocket events:**

- `snapshot`
- `trade`
- `journal_entry`
- `risk_veto`
- `twak_block`
- `quote_rejected` (divergence / stale / liquidity — third skip source beyond policy veto and TWAK block)
- `promotion`
- `demotion`
- `status_change`

---

## 8. Hackathon MVP vs later

| Feature | Hackathon MVP | Later |
|---------|---------------|-------|
| Single agent dashboard | Yes | — |
| Fleet `/agents` | **Yes — read-only list + compare overlay** | Spawn N isolated live wallets |
| Strategy authoring UI (UC-F2) | **Yes — LLM-suggestion builder (§4.8)** | Significance/MC gates, free-form authoring |
| In-app backtest | **Yes — in-sample + sealed OOS, capital-agnostic** | Monte-Carlo / significance robustness |
| Auto-promotion toggle | Hidden / stub | Optional |
| Profit sweep UI | — | Post-hackathon |
| ERC-8004 card | Yes testnet | Per-agent fleet |

---

## 9. Demo moments (UI responsibility)

From backend §5 — what the **frontend must make visible**:

1. **Two-layer risk blocks** — when the Risk Engine vetoes or TWAK refuses (real operation), the risk panel flashes the rule name and the journal line is visible immediately
2. **Explain-every-trade** — journal is first-class nav, not buried
3. **Strategy Versions** — shows selection-by-evidence
4. **Two-layer risk** — side-by-side panel
5. **Promotion marker** — on equity chart
6. **Demotion drama** — banner + journal, not silent state change
7. **Kill switch** — clear disconnected / revoked state in risk panel

---

## 10. Settled product decisions

- **Name:** **Halyrd** — domain **halyrd.xyz**.
- **Evaluation label:** **"Evaluation"** (status reads "Evaluating"); replaces any "Challenge" wording (D11).
- **Profitability bar label:** **"Profitability"** — tooltip "positive expectancy after fees, over the window" (D4).
- **Theme:** **dark default** (matches the Rewynd design tokens, [[references/DESIGN|Rewynd design system]]); light is optional/later.
- **Layout:** **desktop-first** — no mobile-specific work for the hackathon.
- **Force-promote warning copy (D14):** finalize during the HTML-prototype pass — UX microcopy, not a spec blocker.
