# Halyrd — Roadmap (deferred-features tracker)

> Single index of everything **intentionally not built yet** and which future OpenSpec change carries it. Detail/rationale lives in `docs/Halyrd — Architecture.md` (decisions) and `docs/API & DSL Reference.md` (🟡 ROADMAP tier).
>
> **Rule (no diversion):** deferred features are **NOT** written as requirements/scenarios in any active change's delta specs — they live here + in each change's "Out of scope" section. They become real specs only when their change is proposed. This keeps an implementer (human or AI) from accidentally building tomorrow's work today.

## Change map
- **Change #1 — the spine:** `paper-loop` (backend) + `dashboard` (frontend) ← *current*
- **Change #2a — identity**
- **Change #2b — live execution**
- **Change #3 — remaining screens/zones**
- **Post-hackathon —** fleet, strategy authoring, futures

---

## Deferred, by change

### Change #2a — Identity
- ERC-8004 on-chain identity via the bnbagent SDK (BSC testnet)
- `GET /agent/identity` — `erc8004_token_id`, `profile_uri`, bscscan / track-record URLs
- on-chain agent registration

### Change #2b — Live execution
- `LiveExecutor` via TWAK (local signing — keys never leave the machine)
- real TWAK `--quote-only` wiring behind `QuoteVerifier` (replaces the replay feed)
- `twak_block` (physics-layer veto) + `quote_rejected` WS push
- kill switch
- promotion / demotion / live-lockout state transitions
- **`lifecycle_events` table** (PROMOTE/DEMOTE/RE_APPROVE/KILL log) — *deferred from paper-loop (S3)*
- **fee-filter `pre_check()` pre-stage** (cheap gate that saves a real quote call when quotes cost money) — *deferred from paper-loop (S4)*
- TWAK allowlist ⊇ watchlist re-sync (§3.5)

### Change #3 — Remaining screens
- `/research`, `/agents` (fleet), `/risk`, `/config`, `/identity`, `/settings` zones
- their stores: `useRiskStore`, `useTradesStore`, `useConfigStore`

### Post-hackathon — Fleet
- multi-agent spawn (`POST /agents` for real)
- per-agent wallet + identity isolation
- fleet list UI + cross-agent comparison
- "desk manager" cross-agent ranking / allocation — **keep OUT of the schema until then**

### Post-hackathon — Strategy authoring (productized)
- full `StrategySpec` DSL compiler (DSL → `SignalEngine`)
- LLM authoring loop (bounded suggestions) + OOS seal + overfit guards
- in-app backtest builder / `BacktestSession` / `EvaluationRun` wizard
- vetted Python plugin path
- *(Track 2 ships the lighter skill version of this; this row is the productized version.)*

### Deferred — misc
- futures executor + presets (D20)
- QuoterV2 / Smart Router divergence cross-check vs TWAK (optional safety, API & DSL §1 🟡)

---

## Built now (for contrast)
- **paper-loop:** headless paper agent · honest fills · real `risk_veto` · liquidity-ranked watchlist **+ picker** (kept in this slice) · single-agent schema (`agents` singleton, no per-table `agent_id`, `config_versions`). *(De-fleeted in the `single-agent` change.)*
- **dashboard:** `/` equity curve + journal + KPI strip + PAPER badge + watchlist picker.
