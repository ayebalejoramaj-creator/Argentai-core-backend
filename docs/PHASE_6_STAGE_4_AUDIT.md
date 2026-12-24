# Phase 6 — Stage 4 Repository Audit and Implementation Log

Last audited: 2026-12-24
Branch: `phase-6-goals-journal-v2`
Audited commit: `24c690b31e04b75872091a3148c21a1f4429ff36`

## Purpose

Stage 4 implements and evaluates Argentai's trading-strategy system. This log records existing repository functionality before changes, preserves agreed product decisions, and prevents duplicate implementation.

## Verified repository baseline

### Existing strategy architecture

- `app/strategies/contracts.py`: broker-neutral strategy horizons, BUY/SELL/NO_TRADE decisions, evidence references, and validated entry/stop/target price ordering.
- `app/strategies/engine.py`: read-only market context containing instrument, timeframe, candles, quotes, and intelligence evidence; common engine protocol.
- `app/strategies/initial_engines.py`: EMA 9/21 crossover, EMA 20/50 trend confirmation, and SMA 50/200 trend confirmation. Shared ATR stop calculation (1.5 ATR) and 2R target construction.
- `app/strategies/defaults.py`: registers the three indicator engines as the initial strategy set.
- `app/strategies/coordinator.py`: evaluates every configured engine for each instrument, validates engine identity, applies central risk assessment, and reports engine errors independently.
- `app/strategies/service.py`: processes market intelligence, then invokes the coordinator.
- `app/strategies/routes.py`: owner-protected read-only analysis endpoint. Explicitly reports that request-supplied account state is not ledger-verified and that no trade is created or order submitted.

### Existing risk and evidence components

- `app/risk/manager.py`: central risk gate for per-trade risk, daily/weekly loss limits, open-position count, evidence verification/freshness, minimum reward-to-risk, and position sizing.
- `app/risk/sizing.py`: position-risk calculations; missing/unverified contract inputs fail closed.
- `app/intelligence/context.py`, `assembler.py`, `freshness.py`, `quality.py`, `prioritization.py`, `relevance.py`, and `processor.py`: evidence provenance, instrument relevance, source trust, freshness and quality scoring, and evidence prioritization.
- Market candles and quotes are represented by provider-neutral dataclasses in `app/market_data/providers.py`.

### Existing capital, journal, and learning foundations

- `app/goals/`: growth-goal and capital-accounting models, routes, and deterministic evaluation.
- `app/journal/`: persistent trade journal and currency-tagged realized P&L.
- `app/journal/performance.py`: closed-trade performance grouped by environment, currency, strategy and version; win/loss/breakeven, net P&L, profit factor, average R, sample sizes and missing-data quality counts. No currency conversion is performed.
- Evidence-processing and knowledge services already exist, but a dedicated learning loop that converts validated trade outcomes into versioned strategy evaluations/adjustments has not been verified.

### Database and CI

- Alembic migration chain present through `d7a3c9e51f20` (trade P&L currency).
- CI workflow `.github/workflows/tests.yml` runs PostgreSQL 16, installs the package, executes `alembic upgrade head`, `pytest`, and `ruff check .`.
- Latest verified run: [51416841277](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51416841277), commit `4fb547dc2cdc5f4ebe8d75c35993684f574442bb`: migration verification passed, 238 tests passed, Ruff passed.
- The immediately preceding failed run was not a Ruff failure. It contained an obsolete test expecting a 1:1 proposal to remain eligible; the test was corrected to expect hard rejection. The latest run is green.
- Existing workflow runs are pull-request CI runs; this audit did not deploy to Vercel or modify a production database.

## Agreed Stage 4 design decisions

1. The three core trading methodologies are:
   - Trend Pullback.
   - Breakout and Retest.
   - Range Trading.
2. EMA 9/21, EMA 20/50, and SMA 50/200 are retained as supplementary technical confirmation tools. They do not replace the three core methodologies.
3. Short-term, intraday, and long-term are analysis horizons, not the names of the three core trading methodologies.
4. Argentai should assess market regime/conditions and select or prioritize the methodology most suitable for the current climate. It should not blindly force all strategies to trade.
5. Income/yield objectives may influence the opportunity and horizon evaluation, but cannot manufacture signals, promise returns, weaken evidence standards, or override risk controls.
6. Multiple simultaneous positions are permitted when independent opportunities qualify and portfolio risk remains within limits. Current baseline is a maximum of two open positions; do not silently change it.
7. Minimum reward-to-risk is a hard gate at 2:1. Below 2:1 must be rejected, not merely warned.
8. Evidence provenance, freshness, verification, source trust and quality must be respected.
9. NO_TRADE is always valid. Argentai proposes; human approval remains mandatory. No automatic execution.
10. Demo trading is the initial operating mode, not a demo-only product scope. Preserve a future broker/live pathway without enabling live execution.

## Current Stage 4 status — reconciled against branch HEAD (2026-12-24)

The bullets in the original baseline section below describe the repository at the initial 2026-12-23 audit. They are historical findings, not current claims. Subsequent implementation entries in this log supersede them where marked implemented.

### Verified implemented since baseline
- The three agreed core methodologies and the three supplementary EMA/SMA engines are registered.
- Candle-based market-regime classification and regime-aware strategy explanations are present.
- The analysis endpoint collects candles, quotes, news and economic events; evidence is passed through the intelligence processor.
- The central 2:1 minimum reward-to-risk rejection remains enforced.
- Strategy analysis builds risk state from the journal ledger and includes active approval reservations.
- PostgreSQL advisory transaction locking serializes same-environment/same-currency strategy analysis; two-connection lock contention is covered by PostgreSQL CI integration testing.
- Strategy evaluation order can be influenced by one unambiguous active goal in the same environment and currency. Goal priority changes ordering only, not risk limits or approval authority.

### Remaining Stage 4 limitations
- Statistical portfolio correlation is not yet calculated. The latest implementation adds journal-backed instrument-level position and risk aggregation as an exposure inventory, but it does not yet enforce an instrument concentration threshold or infer correlation.
- Risk policy limits are still supplied in the owner-protected analysis request rather than loaded from a server-managed policy store.
- Evidence from news and economic-event providers is explicitly unverified unless source-trust records establish otherwise. Do not imply that ingestion alone verifies a source.
- PostgreSQL advisory-lock contention has an integration test, but high-concurrency/load testing and a Neon-hosted concurrency run have not been completed.
- No backtest or out-of-sample evidence establishes profitability.

Do not reopen already implemented baseline items as new work unless a regression is found. Preserve the remaining limitations as explicit boundaries.

## Stage 4 implementation sequence

1. Keep this audit/decision log current.
2. Add and test market-regime classification using validated candle history.
3. Implement Trend Pullback, Breakout and Retest, and Range Trading as distinct core engines with explicit entry/invalidation/stop/target logic.
4. Retain EMA/SMA engines as supplementary confirmation and expose their role clearly.
5. Add regime-aware strategy selection/prioritization and explain why a strategy is selected or rejected.
6. Strengthen multi-position risk accounting without changing the baseline two-position cap; fail closed when authoritative account/position risk inputs are unavailable.
7. Expand tests for market regimes, strategy boundaries, false signals, evidence, R:R, position limits, and no-execution guarantees.
8. Run full migrations, pytest, and Ruff in CI; inspect exact failing logs and fix before declaring complete.

## Stage 5 handoff — Evidence-Based Learning

Stage 5 begins only after Stage 4 is verified. It should use closed, journaled, currency/environment-separated trade outcomes and strategy/version metadata. Learning must be sample-size-aware, auditable, and evidence-based; it must not silently change live strategy parameters, override risk limits, or treat small samples as proof of profitability. Any proposed strategy change requires explicit versioning, evaluation, and human approval.

## Change log

- 2026-12-23: Initial repository audit captured. Verified current branch/commit, strategy architecture, risk gate, intelligence pipeline, goal/journal foundations, migration chain and latest green CI.
- 2026-12-23: Verified 2:1 reward-to-risk is now a hard rejection in `app/risk/manager.py`; the outdated warning-only test was corrected. Latest CI: 238 passed; Ruff passed.


## Implementation update — 2026-12-23

### Added in this implementation pass

- `app/strategies/market_regime.py`: transparent candle-based classification for TRENDING_UP, TRENDING_DOWN, RANGING, VOLATILE, and UNCERTAIN; inadequate history fails to UNCERTAIN.
- `app/strategies/core_engines.py`: separate Trend Pullback, Breakout and Retest, and Range Trading engines. The range engine checks for room to support a 2R target; the breakout engine requires a retest rather than chasing the initial break.
- `app/strategies/defaults.py`: registers the three core methodologies alongside the three existing EMA/SMA supplementary engines (six total).
- `app/strategies/coordinator.py` and `app/strategies/routes.py`: expose the assessed market regime and reason in each strategy evaluation.
- `app/risk/manager.py`: adds `open_risk_reserved` to account risk state and subtracts that reservation from remaining daily/weekly risk budgets; this supports multiple open positions without treating each new position's risk budget as independent of already-reserved exposure.
- Tests added in `tests/test_core_strategies.py` and updated in the strategy service, registry, and route suites.

### Verification

- Run `51418293928`, commit `b463f4b4ad23e2817e0b00bd3b60baa6255ab4ae`: completed successfully.
- 249 tests passed; Ruff passed; Alembic migration verification passed.
- This run includes the market-regime response metadata and open-risk reservation changes.

### Remaining Stage 4 work — not yet complete

1. **Yield-objective-aware prioritization:** the strategy analysis path does not yet consume the persisted income goal to prioritize suitable horizons/opportunities. Goals must influence evaluation priorities only, never override risk, evidence, or NO_TRADE.
2. **Portfolio-level position accounting:** current state enforces the configured open-position count (baseline two), but the analysis request still supplies account state and does not load authoritative open positions, reserve aggregate stop risk, or calculate correlation/exposure. Multiple positions are allowed within the two-position baseline, but portfolio-level risk is not yet ledger-integrated.
3. **Evidence integration:** the current strategy route collects candles only; it passes no quotes, news or economic events. The assembler marks provider candles unverified, so real endpoint directional proposals fail the central verification gate until a defensible provider-verification policy is integrated. Do not weaken this gate by simply marking all provider data verified.
4. **Strategy validation:** synthetic rule tests are not profitability evidence. A reproducible backtest with costs/spread/slippage, out-of-sample validation, and strategy/version attribution remains necessary before claiming any strategy has an edge.
5. **Final end-to-end acceptance:** verify market-regime selection, strategy outputs, sizing, multi-position accounting, evidence gate, approval record, and no-execution guarantees together.

Stage 4 is therefore **in progress**, not complete. Stage 5 must not begin until these blockers are addressed or explicitly scoped and accepted.


## Implementation update — authoritative journal risk snapshot (2026-12-23)

### Implemented

- Added `app/risk/ledger.py` to derive account risk state from persistent journal trades.
- Strategy analysis now loads risk state from the journal instead of trusting caller-supplied daily loss, weekly loss, open-trade count, or reserved-risk values. The old request field is accepted temporarily for compatibility but ignored.
- Analysis is scoped to an explicit environment (`DEMO`, `LIVE`, or `BACKTEST`).
- Open positions count toward the environment's open-position cap. Their planned risk is reserved only when its explicit currency matches the risk policy currency; currencies are never converted or combined.
- Closed-trade losses are calculated from realised P&L in the policy currency, using UTC daily and Monday-to-current-week windows. Positive P&L does not erase gross realised losses for limit calculations.
- An open trade with missing/invalid planned risk, or a recent closed trade with missing realised P&L/currency, makes the snapshot incomplete. Directional proposals are rejected with `ACCOUNT_LEDGER_INCOMPLETE`; missing currency is never inferred.
- Added tests for environment/currency separation, open-risk reservation, incomplete records, and the fail-closed risk gate.

### Verification

- Run [51444203025](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51444203025), commit `1c32dc8e11c71c4235053dd05d730e6236291dfe`: migration check passed, 254 tests passed, Ruff passed.
- Run [51444344839](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51444344839), commit `edafd2b6b747f79b213b1268f057e6767ac17146`: migration check passed, 255 tests passed, Ruff passed.
- No Production deployment or Production database migration was performed.

### Remaining risk-accounting gap

- The current ledger snapshot accounts for actual open trades, but it does not yet persistently reserve risk for proposals awaiting human review. Two separate analysis requests could therefore still read the same remaining budget before either proposal becomes an open journal trade.
- The existing approvals subsystem is the natural lifecycle to extend, but reservation creation, expiry, approval/rejection release, approved-proposal consumption by a journal trade, and transaction-level serialization must be implemented and tested before concurrent proposal allocation can be called safe.
- Until that lifecycle is complete, the system must not claim that concurrent proposals are protected from double allocation.



## Implementation update — durable proposal risk reservations (2026-12-23)

### Implemented

- Strategy review requests now persist the proposal's explicit environment, risk currency, risk budget, position size, instrument and direction in the existing approval record. No schema migration was needed; the existing JSON action field, expiry and trade link are reused.
- The authoritative risk ledger now includes unexpired `PENDING` and `APPROVED` strategy proposals that have not yet been linked to a journal trade.
- Each active reservation consumes one position slot. Its risk amount is added only when its explicit currency matches the selected account policy currency. Other-currency reservations still count against the position cap but are never converted or added to the selected currency's risk.
- Rejected and expired proposals release their reservation. An approved proposal keeps its reservation until it expires or is consumed by a matching journal trade.
- Journal trade creation can consume an approval only once. The route verifies approval status, expiry, environment, instrument, direction, strategy/version, timeframe, entry/stop/target, risk currency, risk budget and position size; it then links `ApprovalRecord.trade_id` to the new trade in the same database transaction.
- The strategy coordinator now allocates risk sequentially across engines in one analysis batch, updating its local risk snapshot after each eligible proposal rather than giving every engine the same starting budget.
- PostgreSQL strategy-analysis requests acquire a transaction-scoped advisory lock keyed by environment and account currency. The lock is held through ledger reading, proposal creation and commit, preventing two analysis requests for the same account scope from reserving the same observed budget concurrently.
- Strategy analysis now creates review requests only for proposals that pass the central risk gate. It still does not create a trade or submit an order.

### Verification

- Reservation accounting tests cover active pending/approved proposals, currency/environment separation, missing reservation metadata and rejection release.
- Coordinator tests cover sequential risk allocation and pending proposals consuming the open-position cap.
- Journal route tests cover matching an approved proposal to a trade and preventing a second consumption.
- CI run [51446533277](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51446533277), commit `61f35b12e06d0dafe81a667f917b0dc525d9971d`: Alembic migration check passed and 257 tests passed; Ruff then identified one import-order issue in the new risk-ledger test, corrected in the subsequent commit.
- Final code verification: [run 51446767679](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51446767679), code commit `6f1ac6d0a8412af0cf6197d537ac4ebd7702b3f3`: Alembic migration check passed, 260 tests passed, Ruff passed.
- No Production deployment, Production database migration, PR merge or broker execution was performed.

### Boundaries / remaining verification

- The advisory-lock implementation is PostgreSQL-specific; SQLite route tests exercise reservation behaviour but do not stress-test simultaneous PostgreSQL requests. A dedicated concurrent PostgreSQL integration test remains desirable before claiming load-tested concurrency.
- Risk policy limits are still explicitly supplied to the owner-protected analysis request; this change makes proposal reservations durable but does not move risk-policy configuration into a server-managed policy store.
- Approved reservations expire at the existing review-request expiry. A trade must be linked before that expiry or the reservation is released.



## Implementation update — PostgreSQL risk-lock concurrency verification (2026-12-24)

### Added
- Added `tests/test_postgres_risk_lock_concurrency.py`, a PostgreSQL-only integration test using two independent SQLAlchemy connections and transactions.
- The test holds the first transaction's environment/currency advisory lock open while the second transaction attempts the same lock, then verifies the second acquisition timestamp is not earlier than the first transaction's completion timestamp.
- The test skips when `DATABASE_URL` is not PostgreSQL, so SQLite-only test runs do not create a false concurrency pass.

### Verification
- CI run [51601556685](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51601556685), commit `9be0169e859b8fac10f4cc581713185f3160752d`: PostgreSQL 16 service initialized; Alembic migration verification passed; **261 tests passed** (one existing Starlette/httpx deprecation warning); Ruff passed.
- The new concurrency test ran and passed against the CI PostgreSQL 16 service.
- This verifies advisory transaction-lock serialization on PostgreSQL in CI. It is not a Neon-specific load/stress benchmark; the attempted direct Neon tool calls did not establish two independent concurrent backend sessions and are not counted as evidence.
- No Neon preview data was changed, no Production database migration or deployment occurred, and no PR merge or broker execution occurred.

### Updated boundary
- Basic two-session PostgreSQL lock contention is now integration-tested. High-concurrency/load testing and a Neon-hosted concurrency run remain separate future validation; do not describe this as a full load test.

- 2026-12-24: Added a two-connection PostgreSQL advisory-lock contention integration test. Run [51601556685](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51601556685), commit `9be0169e859b8fac10f4cc581713185f3160752d`: PostgreSQL 16 service and Alembic verification passed; 261 tests passed including the new concurrent lock test; Ruff passed. This is PostgreSQL CI integration coverage, not a Neon-specific load benchmark.


## Implementation update — goal-aware strategy horizon priority (2026-12-24)

### Repository findings
- Income goals were persisted and evaluated independently, but strategy analysis did not read an active goal.
- Strategy engines already declare SHORT_TERM, INTRADAY, or LONG_TERM horizons.
- StrategyCoordinator already allocates risk sequentially, so evaluation order also determines which eligible proposal is assessed first when risk budget is constrained.

### Implemented
- Added `app/goals/strategy_priority.py` with an explicit, tested horizon-order mapping for DAILY, WEEKLY, MONTHLY, and YEARLY goals.
- Strategy analysis now reads active goals matching the account currency and current effective window.
- Only one unambiguous active matching goal may influence strategy ordering. No matching goal or multiple matching goals preserves the existing default order.
- Goal context and the applied horizon order are included in the analysis response.
- The goal changes evaluation/allocation order only. It does not change risk policy, sizing, minimum reward-to-risk, evidence validation, human approval, or execution authority.

### Tests and verification
- Added tests for every supported goal-period mapping, invalid goal periods, constrained-budget ordering, and route-level goal selection.
- Initial CI runs exposed a missing route import and two Ruff issues; these were corrected in subsequent commits.
- Final code verification: [GitHub Actions run 51603117782](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51603117782), code commit `3b502c453fb7be7527178f4c22d7dbfb3be3ec38`: PostgreSQL migration verification passed, the full test suite passed (**268 tests passed**, one non-blocking deprecation warning), and Ruff passed.
- The CI job completed successfully, including PostgreSQL service initialization, migration verification, tests, and code-style checks.

### Design boundary
- Goal progress is not calculated from trades because the existing goal evaluation flow uses owner-reported P&L snapshots and journal P&L is not yet safely aggregated into a single verified goal ledger.
- No profitability or goal-achievement inference is made from the prioritisation mapping.


## Implementation update — environment-isolated, journal-backed goal accounting (2026-12-24)

### Repository findings
- Income goals and capital movements previously had no environment field.
- Goal evaluations accepted owner-entered realised P&L, even though the trade journal already persisted realised P&L and its explicit currency.
- Strategy horizon prioritisation matched active goals by currency only, which could allow a goal from another environment to influence analysis ordering.

### Implemented
- Added Alembic revision `f2a7c9d1e5b3` to add an environment field to income goals, capital movements, and goal-evaluation snapshots, plus a scoped capital-movement index.
- New goal and capital-movement writes require an explicit `DEMO`, `LIVE`, or `BACKTEST` environment. Capital-movement reads also require an environment filter.
- Historical rows are left with `environment = NULL`; no unsupported assumption or backfill assigns them to DEMO. Legacy goals without an environment cannot be evaluated or used to prioritize strategies.
- Goal revisions must preserve environment as well as currency and period.
- New goal evaluations no longer accept owner-reported P&L. Realised P&L is summed from closed journal trades in the same environment and evaluation window, and only trades whose explicit P&L currency matches the goal currency contribute. No currency conversion is performed.
- Closed trades with missing closure timestamps, or in-period trades with missing P&L/currency, stop evaluation with a conflict instead of silently understating or overstating results.
- Deposits and withdrawals are included only when environment and currency match the goal. Strategy horizon prioritisation now selects goals from the same environment as the analysis request.
- Tests verify that LIVE trades/deposits do not affect a DEMO evaluation and that incomplete journal P&L fails closed.

### Verification
- CI run [51604543957](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51604543957), code commit `7af46bc29b9df775448ef01b421c89ddf31eb632`: PostgreSQL migration verification passed; **269 tests passed** (one existing Starlette/httpx deprecation warning); Ruff passed.
- PostgreSQL was the ephemeral CI service. No Neon data, Production database, deployment, PR merge, or broker execution was changed or performed.

### Boundaries
- This creates environment-separated goal accounting, but does not establish broker statement reconciliation or independently verify owner-entered capital movements.
- Historical goals, capital movements, and evaluation snapshots remain unassigned until their environment can be established from reliable evidence; they are not silently reclassified.


## Implementation update — strategy analysis evidence integration (2026-12-24)

### Repository findings
- The strategy-analysis route previously collected candles only and passed empty article, event, and quote collections to the intelligence processor.
- The application already registered public news and economic-calendar providers in `app.main` lifespan state.
- The intelligence assembler already supported news, economic events, candles, quotes, and stored knowledge references, with provenance and freshness metadata.
- Market, news, and economic-event evidence is deliberately assembled as UNVERIFIED. No provider-level trust/verification policy exists that would justify promoting those sources.
- The central risk gate rejects directional proposals when their signal evidence is unverified or stale.

### Implemented
- Strategy analysis now collects candles and an optional live quote from the selected market-data provider, news from the selected registered news provider, and economic events from the selected registered calendar provider.
- Default providers are `official_rss` for news and `showmytrades` for the calendar; both remain selectable from the registered provider list.
- Collection runs concurrently. If any requested collection path errors, analysis stops with a gateway error before strategy evaluation or review-request reservation.
- Strategy analysis now loads stored knowledge documents and source trust metadata through `KnowledgeService` and the existing intelligence assembler.
- The response reports candle, quote, news, event, and knowledge counts, plus evidence verification-status counts.
- Added route tests with fake providers and a stored VERIFIED knowledge document from a TRUSTED source. The test confirms news and events enter the intelligence context, while incoming candle/news/event records remain unverified.
- Intelligence assembly failures now fail closed and do not continue to proposal creation.

### Verification
- CI run [51605182535](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51605182535), code commit `24c690b31e04b75872091a3148c21a1f4429ff36`: PostgreSQL migration verification passed; **269 tests passed** (one existing Starlette/httpx deprecation warning); Ruff passed.
- The test suite verifies that the route includes stored knowledge, news, and calendar data without changing the unverified status of the new provider evidence.

### Boundaries
- This change assembles and exposes additional evidence; it does not make the strategy engines interpret headlines or event outcomes as directional signals.
- No provider evidence was automatically marked VERIFIED or TRUSTED. The central risk gate and human-approval requirement remain unchanged; unverified evidence continues to block directional review eligibility.
- News and event records fetched during a strategy-analysis request are used in that request's intelligence context; this path does not persist those fetched records. The separate news and economic-event collection endpoints retain their existing persistence behaviour.
- No new provider trust policy, backtest result, profitability claim, Production deployment, Production migration, PR merge, or broker execution was introduced.

## Branch-head audit reconciliation — 2026-12-24

- Audited branch HEAD: `24c690b31e04b75872091a3148c21a1f4429ff36`.
- The latest branch-head CI run [51605182535](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51605182535) completed successfully: PostgreSQL migration verification, test suite and Ruff checks all passed. The preceding recorded Stage 4/5 verification runs remain listed in their implementation entries.
- Phase Six Stage Four remains the active strategy-system audit/editing scope. The Stage Five goal and capital-accounting work is already present in this branch and is recorded below; this reconciliation does not restart it or relabel it as another phase.
- No merge, Production deployment, Production database migration, or broker execution was performed.


## Implementation update — instrument-level exposure inventory (2026-12-24)

### Implemented
- `AccountRiskState` now exposes per-instrument open-position counts and risk reservations.
- The authoritative ledger aggregates open journal positions and unconsumed active proposal reservations by normalized instrument.
- Risk amounts are added to an instrument's reserved-risk total only when their explicit risk currency matches the selected account policy currency. Positions and proposals in other currencies still appear in instrument position counts, but their risk values are not converted or combined.
- An active proposal missing an instrument identifier makes the ledger incomplete; the system does not guess its instrument.
- No new database schema or migration was required. The inventory is diagnostic/accounting data only; no unapproved concentration threshold has been invented and no statistical correlation is claimed.

### Verification status
- Added/updated ledger tests for open journal positions, mixed risk currencies, active proposal reservations, and incomplete proposal metadata.
- Code commits: `64caeae5`, `b7a5593c`, `aae3553c`.
- CI run [51605806383](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51605806383), formatting-fix commit `d240f90d585c762ce57326b0d56384edcac722a3`: PostgreSQL migration verification passed, **269 tests passed**, and Ruff passed.

### Remaining work
- Define and approve explicit concentration limits before instrument exposure can become a rejection rule.
- Add aligned historical-return collection and a statistically defined correlation methodology before claiming portfolio correlation controls.
- Continue to preserve the global currency-scoped stop-risk budget and the two-position cap.


## Implementation update — synchronized return-correlation calculator (2026-12-24)

### Repository findings
- Market candles are persisted in `market_data_records` with provider, instrument, timeframe, observation timestamp, received timestamp, OHLC values, and source reference.
- The protected `/api/v1/market-data/collect` endpoint can collect and persist one instrument/timeframe at a time. Its current request lookback is limited to 168 hours.
- The strategy-analysis route collects candles for the requested instrument for the current analysis but does not persist those fetched candles. Portfolio correlation therefore cannot yet be treated as an integrated, continuously available risk control.
- Existing data collection and strategy-analysis paths do not provide a common synchronized multi-instrument return series. No correlation threshold or minimum-sample policy is defined in the repository.

### Implemented
- Added `app/risk/correlation.py` as a pure measurement utility for pairwise Pearson correlation of synchronized log returns.
- Requires one explicit provider and timeframe; refuses mixed-source or mixed-timeframe input.
- Uses only exact adjacent fixed-duration intervals. Missing candle intervals are skipped rather than bridged, preventing an artificial multi-period return from being treated as a single-period return.
- Requires the caller to supply `minimum_observations`; no sample-size policy or correlation rejection threshold is invented.
- Reports insufficient aligned observations and zero-variance series as unavailable correlation values, not as zero correlation.
- Supports fixed intervals from 1 minute through 1 week. Monthly intervals are deliberately unsupported because month lengths vary.
- Added unit tests for positive and inverse correlation, missing intervals, mixed provider rejection, zero variance, unsupported timeframe, and explicit sample-size requirements.

### Boundaries
- The calculator is not yet connected to the journal's open-instrument inventory, persisted market-data queries, strategy analysis, or the central risk gate.
- It is a measurement foundation only. No concentration threshold, correlation cluster limit, portfolio rejection, or safety claim is implemented.
- Before integration, the system still needs a supported multi-instrument history collection/read path, a defined observation/sample policy, freshness and provenance rules, and an explicitly approved correlation/concentration policy.
- No database migration, Production deployment, Production database change, PR merge, or broker execution was performed.
- The new calculator and tests are awaiting their own CI run; do not describe this increment as verified until that workflow succeeds.


### Correlation calculator CI correction — 2026-12-24

- Initial correlation-calculator CI run [51606108284](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51606108284) completed with migration verification passed and 274 tests passed, 1 failed. The only failure was an exact-equality assertion for inverse correlation: Decimal rounding produced -0.9999999999999999999999999996 rather than exactly -1.
- Corrected the test to assert a tight Decimal tolerance around -1; production calculation logic was not changed.
- Correction commit: `f934d70bfee217614eaa8b82fe96c3b9449f4e59`. Awaiting a fresh CI run; correlation calculator is not yet marked CI-verified.


## Implementation update — persisted multi-instrument candle history (2026-12-24)

### CI correction and correlation calculator verification
- The corrected correlation test was verified by CI run [51606317329](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51606317329): PostgreSQL 16 service initialized, Alembic migration verification passed, **275 tests passed**, and Ruff passed. One existing Starlette/httpx deprecation warning remains non-blocking.
- This supersedes the earlier statement that the correlation calculator was awaiting CI. The calculator and its unit tests are CI-verified; it remains a measurement-only utility, not a risk gate.

### Implemented
- Added `app/market_data/history.py` with a read-only `load_candles_by_instrument` query for multiple instruments over one explicit provider, timeframe and aware time window.
- The loader returns each requested instrument (including empty histories) with candles ordered by observation time and preserves provider identity, OHLC, volume, receipt time and source reference.
- It rejects blank/duplicate normalized instruments, invalid time windows and persisted candles with incomplete OHLC. It does not collect missing data, bridge gaps, infer trust, or determine sample/freshness eligibility.
- Added unit tests for normalized multi-instrument retrieval, provider/timeframe metadata, empty input, invalid arguments and incomplete stored candles.

### Verification boundary
- The history-loader code and tests are committed as `c5ee4f0c321586fa5bc683b0aa9475624e380c7b` and `8bd911d913e93cde8f418e6ab8e52fde19a3dfdf`. CI run [51611989237](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51611989237) is required to verify the final branch head; do not mark this loader CI-verified until that run passes.
- The loader is not yet integrated with the journal instrument inventory, correlation calculator, strategy analysis or central risk gate. No schema migration, concentration limit, minimum sample policy, freshness policy, Production change, PR merge or broker execution was introduced.


## Implementation update — persisted portfolio correlation reporting (2026-12-24)

### Implemented
- Added `app/risk/portfolio_correlation.py` to compose the read-only multi-instrument candle-history loader with the existing pairwise log-return correlation calculator.
- The caller must explicitly supply instruments, provider, timeframe, start/end window, `minimum_observations`, and an aware `as_of` timestamp.
- The report includes each requested instrument's candle count, first/latest observation timestamps, latest receipt timestamp, and elapsed observation/receipt ages.
- Empty instrument histories are reported explicitly. Pair results retain the calculator's aligned-return counts and statuses.
- Freshness is descriptive only: no stale/fresh threshold, sample policy default, trust promotion, concentration limit, portfolio rejection, strategy-coordinator integration, or central risk-gate behavior was introduced.
- Added focused unit tests and a PostgreSQL integration test that persists two instruments through `MarketDataStorageService`, reads them through the history loader, and verifies the resulting pairwise correlation and history ages.

### Verification status
- Implementation commits: `61d0b2b4`, `eb936073`, `aba474cb`, and import cleanup `7e019901`.
- Latest branch head: `7e0199017dd268220d2b652e3900bda2d62f7799`.
- CI for this new increment is pending. The most recent green run [51612439557](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51612439557) verifies the preceding RSS test-window correction, not these new correlation-report files.
- No schema migration, Production database change, deployment, PR merge, or broker execution was performed.


## CI verification correction — persisted portfolio correlation reporting (2026-12-24)

- This entry supersedes the earlier “Verification status” paragraph in the persisted portfolio-correlation reporting implementation update, which said CI was pending.
- The latest branch-head commit is `059bb6acdd4f136415d722e5b7a5179642482c43`.
- GitHub Actions run [51612853986](https://github.com/ayebalejoramaj-creator/Argentai-core-backend/actions/runs/51612853986) completed successfully on that exact commit.
- PostgreSQL 16 service initialization and `alembic upgrade head` passed; pytest collected **289 tests and all 289 passed** (one existing Starlette/httpx deprecation warning); `ruff check .` passed.
- The persisted history loader, portfolio correlation report, unit tests, and PostgreSQL integration test are therefore CI-verified on the current branch head.
- This remains a measurement/reporting foundation only. No correlation/freshness/concentration policy threshold, central risk-gate integration, schema migration, Production database change, deployment, PR merge, or broker execution was introduced.
- PR #5 remains open and draft. No merge was performed.
