# Track 2 — CMC Strategy Skill

> **Deliverable:** a portable CMC Skill that turns plain-English + CMC data into a backtestable `StrategySpec`. Submitted to DoraHacks by **Jun 21** (build-window end); no on-chain registration (that's Track 1).
> **Prize:** Track 2 Strategy Skills ($6,000, 3 winners) + cross-track **Best Use of Agent Hub**. Discretionary panel.
> **Related:** [[Halyrd — Architecture]] · [[API & DSL Reference]] §3 (DSL pipeline) · [[Halyrd — Frontend]] §4.8 (in-app builder).

---

## 1. Dual-track framing — one skill, two surfaces

The same CMC Skill is **both** the Track 2 standalone deliverable **and** the system prompt that drives the in-app builder (UC-F2). `SKILL.md` is the single source of truth — the app loads it; a judge pastes it. They cannot drift because there is only one file.

- **Track 1** = a live spot agent trading real (small) capital via TWAK.
- **Track 2** = the skill, extracted to standalone, that authored the strategies Track 1 runs.

So Track 2's marginal cost is **packaging + a validator + examples**, not a second build. The hand-refined live strategy doubles as the headline Track 2 showcase; the skill generates additional ones.

## 2. Settled decisions (2026-06-18)

| #    | Decision                                           | Detail                                                                                                                                                                                                                                                  |
| ---- | -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T2-1 | **Ambition: strong claim, lean bundle**            | Aim for a solid Track 2 placement + Best Use of Agent Hub, without over-investing in standalone polish.                                                                                                                                                 |
| T2-2 | **Validator only — no standalone backtest runner** | The bundle proves specs are *well-formed and backtestable* (schema + look-ahead + mode + fee-blind). Actual backtesting is demoed via the app, not a stripped standalone engine. Revisit only if stripping the app compiler turns out cheap.            |
| T2-3 | **Skill authors spot *and* futures specs**         | Track 2 is spec-only (no execution), so the spot-only executor constraint doesn't apply. `market_mode` availability is restricted to spot by the *app*, not by the skill. Broadens the showcase (funding plays, market-neutral) at zero execution cost. |
| T2-4 | **Showcase = 3 CMC-native families**               | (1) F&G-driven mean-reversion, (2) funding-rate regime switch, (3) OHLCV+volume momentum. Leans on data CMC has that a generic price feed doesn't → Best Use of Agent Hub. One is the hand-refined live strategy.                                       |

**Open:** confirm the CMC Skills-library **manifest format** (likely an Anthropic-style `SKILL.md` with `name`/`description` frontmatter; CMC may have its own schema). Quick confirm, not a blocker.

## 3. `SKILL.md` anatomy (self-contained — works in any LLM, zero app)

1. **Frontmatter** — `name`, `description` (Skills-library discovery).
2. **Role + hard constraints** — "Turn plain-English + CMC data into a *valid, backtestable* `StrategySpec`. Emit spec **+ rationale**. Never tune against results, never write Python, never execute."
3. **The DSL contract, inline** — ~10 indicators (`price_vs_sma, rsi, fear_greed, funding_rate, volume_vs_avg, breakout_high/low, macd, bollinger, ema_trend, atr`); operators (`<= >=`, crossover/crossunder); `all_of/any_of`; signals by `market_mode` (spot: `BUY/SELL/HOLD/STAND_ASIDE`; futures: + `SHORT/CLOSE_SHORT`); `regime_filter.stand_aside_when`; params. **This is the shared source of truth** the app also loads.
4. **CMC data dictionary** — each indicator → CMC Agent Hub source + field (price/OHLCV → Agent Hub OHLCV; `fear_greed` → F&G; `funding_rate` → derivatives; `volume_vs_avg` → OHLCV volume; optional social). Notes free-tier availability.
5. **Authoring rules** — `market_mode` first; ≤3 knobs marked tunable with candidate sets + defaults.
6. **Validation rules** (mirrored in `validate_spec.py`) — schema-valid · mode/signal consistency (no `SHORT` in spot) · no look-ahead · fee-blind (must clear the fee filter / positive expectancy after fees) · overfit cap.
7. **Output format** — YAML spec + short rationale (the "explain" half).
8. **2–3 worked NL→spec examples.**
9. **Standalone judge instructions** (§5).

## 4. Standalone bundle (ships to DoraHacks)

Reuses the app's compiler/validator — shared code, not a fork:

- `SKILL.md` (§3)
- `validate_spec.py` — schema + look-ahead + mode + fee-blind checks (the proof a spec is backtestable)
- `examples/` — 3 NL prompts → generated specs → report cards (T2-4 families)
- `sample_data/` — a CMC/Binance sample so examples are reproducible offline
- `README` — the judge path (§5)

No standalone backtest runner (T2-2).

## 5. The judge's path (≈60 seconds, no app, no on-chain)

1. Paste `SKILL.md` + a sample CMC data slice + an NL prompt ("momentum strategy for ETH using RSI+MACD+F&G") into any LLM.
2. LLM returns a `StrategySpec` YAML + rationale.
3. `python validate_spec.py spec.yaml` → passes schema / look-ahead / mode / fee-blind.
4. Cross-reference the `examples/` report cards to see specs that were backtested in the app.

Reproducible; that's the "technical execution / on-chain piece is real" bar adapted to a no-execution track.

## 6. Judging-criteria map (discretionary panel)

| Criterion | How we win it |
|---|---|
| **Technical execution** | Real DSL → backtestable spec; validator catches look-ahead & fee-blindness; reproducible bundle. |
| **Originality** | "A strategy generator that refuses to fool itself" — fee-blind + look-ahead guards + the OOS seal (see [[API & DSL Reference]] §3). Quantopian-for-crypto with built-in anti-overfit. |
| **Real-world relevance** | The same skill drives a real self-custodial live agent (Track 1). Not a toy generator. |
| **Demo** | The 60-second paste → spec → validate path (§5). |
| **Best Use of Agent Hub** | CMC-unique signals (F&G, funding, OHLCV) are first-class in the DSL and the showcase families (T2-4). |
