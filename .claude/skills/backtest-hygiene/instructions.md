# Backtest Hygiene

Invoke this skill whenever touching signal code, alpha discovery, the eval loop,
or any strategy logic under `ctg/engine/`.

## Checklist

Before any change to signal or strategy code is committed, verify every item:

### 1. Look-ahead bias
- [ ] No future data leaks into current-bar decisions. Every feature must use
      only data available at or before the signal's timestamp.
- [ ] `price_features()` uses `.tail()` / historical slices, never `.shift(-n)`.
- [ ] Scenario probabilities are derived from data up to `run_ts`, not beyond.
- [ ] If the eval loop joins snapshots to forward prices, the join is strictly
      `future.ts > snapshot.run_ts` (see `evals.py:_forward_returns`).

### 2. Survivorship bias
- [ ] The universe (`data/universe.py`) includes delisted / suspended names for
      the backtest period, or the backtest documents that it doesn't.
- [ ] Signals that targeted a name later removed from the universe are still
      counted in hit-rate and IC calculations.

### 3. Transaction costs
- [ ] The paper portfolio's rebalance (`portfolio/paper.py`) accounts for
      slippage and brokerage. If not yet modelled, document the assumption.
- [ ] Any Sharpe or return figure disclosed in a README or report states whether
      costs are included.

### 4. Out-of-sample discipline
- [ ] Factor weights learned by `evals.py:_update_weights` are blended with a
      prior (`blend=0.5`) — never pure in-sample fit.
- [ ] Any new factor added to `alpha.py:discover()` has been tested on a held-out
      date range before merging.
- [ ] The eval horizon (`horizon_days`) matches the signal's intended holding
      period (~21 trading days for a "~1 month" signal).

### 5. Timestamp integrity (run the validator below)
- [ ] `python .claude/skills/backtest-hygiene/validate_timestamps.py` exits 0.

## Validation script

Run after every change to signal or eval code:

```bash
python .claude/skills/backtest-hygiene/validate_timestamps.py
```

It checks:
- Every `alpha_snapshots.run_ts` has a corresponding price bar at or before that
  timestamp for each symbol in the snapshot.
- No snapshot's `entry_close` matches a future bar's close (which would indicate
  the snapshot used a not-yet-available price).
- Forward-return joins in the eval loop are strictly forward-looking.

## When to invoke

- Editing anything under `ctg/engine/` (signals, alpha, evals, scenarios, regime, quant)
- Adding a new factor to the alpha discovery engine
- Changing the eval loop's horizon or weight-learning parameters
- Modifying the paper portfolio's sizing or rebalance logic
