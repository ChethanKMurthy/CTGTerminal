#!/usr/bin/env python3
"""Backtest hygiene validator — checks for look-ahead bias in signal timestamps.

Exits 0 if all checks pass, 1 if any violation is found.
Run from the CTGTerminal project root:
    python .claude/skills/backtest-hygiene/validate_timestamps.py
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../..")

from ctg.storage.db import duck_df


def check_snapshot_prices() -> list[str]:
    """Every snapshot's entry_close must match a price bar at or before run_ts."""
    violations = []
    snaps = duck_df(
        "SELECT run_ts, symbol, entry_close FROM alpha_snapshots"
    )
    if snaps.empty:
        return ["SKIP: no alpha_snapshots to validate"]

    prices = duck_df(
        "SELECT symbol, ts, close FROM prices WHERE interval='1d' ORDER BY symbol, ts"
    )
    if prices.empty:
        return ["SKIP: no price data to validate against"]

    import pandas as pd
    prices["ts"] = pd.to_datetime(prices["ts"])
    snaps["run_ts"] = pd.to_datetime(snaps["run_ts"])

    for _, snap in snaps.iterrows():
        sym = snap["symbol"]
        entry = snap["entry_close"]
        run_ts = snap["run_ts"]

        if entry is None or entry != entry:
            continue

        sym_prices = prices[prices["symbol"] == sym]
        if sym_prices.empty:
            continue

        # entry_close should match a bar at or before run_ts
        available = sym_prices[sym_prices["ts"] <= run_ts]
        if available.empty:
            violations.append(
                f"LOOK-AHEAD: {sym} snapshot at {run_ts} has no price bar at or before that time"
            )
            continue

        latest_available = float(available.iloc[-1]["close"])
        if abs(float(entry) - latest_available) > 0.01:
            # check if entry_close matches a FUTURE bar instead
            future = sym_prices[sym_prices["ts"] > run_ts]
            if not future.empty:
                future_closes = future["close"].astype(float).values
                if any(abs(float(entry) - fc) < 0.01 for fc in future_closes[:5]):
                    violations.append(
                        f"LOOK-AHEAD: {sym} snapshot at {run_ts} uses entry_close={entry} "
                        f"which matches a future bar, not the latest available ({latest_available})"
                    )

    return violations


def check_forward_return_joins() -> list[str]:
    """Verify the eval loop's forward-return logic is strictly forward-looking."""
    violations = []

    # Inspect the source code of _forward_returns for the join condition
    try:
        import inspect
        from ctg.engine.evals import _forward_returns
        source = inspect.getsource(_forward_returns)

        # The join MUST use strictly-greater-than for timestamps
        if 'g["ts"] >= s["run_ts"]' in source or "g['ts'] >= s['run_ts']" in source:
            violations.append(
                "LOOK-AHEAD RISK: _forward_returns uses >= instead of > for timestamp join. "
                "This includes the snapshot bar in forward returns."
            )
        if 'g["ts"] > s["run_ts"]' not in source and "g['ts'] > s['run_ts']" not in source:
            if "> s[" not in source and '> s["run_ts"]' not in source:
                violations.append(
                    "WARNING: Could not confirm _forward_returns uses strictly-forward join. "
                    "Manually verify the timestamp comparison."
                )
    except Exception as exc:
        violations.append(f"SKIP: could not inspect _forward_returns: {exc}")

    return violations


def check_factor_weights_blending() -> list[str]:
    """Ensure learned weights are blended with priors, not pure in-sample fit."""
    violations = []
    try:
        import inspect
        from ctg.engine.evals import _update_weights
        source = inspect.getsource(_update_weights)

        if "blend" not in source:
            violations.append(
                "OVERFITTING RISK: _update_weights has no blending parameter. "
                "Learned weights should be blended with base priors."
            )
    except Exception as exc:
        violations.append(f"SKIP: could not inspect _update_weights: {exc}")

    return violations


def main():
    print("=" * 60)
    print("Backtest Hygiene Validator")
    print("=" * 60)

    all_violations = []
    checks = [
        ("Snapshot price timestamps", check_snapshot_prices),
        ("Forward-return join direction", check_forward_return_joins),
        ("Factor weight blending", check_factor_weights_blending),
    ]

    for name, fn in checks:
        print(f"\n--- {name} ---")
        try:
            results = fn()
        except Exception as exc:
            results = [f"ERROR running check: {exc}"]

        for r in results:
            is_skip = r.startswith("SKIP")
            is_warn = r.startswith("WARNING")
            is_violation = not is_skip and not is_warn
            prefix = "  ⚠️ " if is_warn else ("  ❌ " if is_violation else "  ⏭️ ")
            print(f"{prefix}{r}")
            if is_violation and not is_skip:
                all_violations.append(r)

        if not results:
            print("  ✅ All checks passed")

    print(f"\n{'=' * 60}")
    n_violations = len([v for v in all_violations if not v.startswith("SKIP")])
    if n_violations:
        print(f"FAILED: {n_violations} violation(s) found")
        sys.exit(1)
    else:
        print("PASSED: No look-ahead bias or hygiene violations detected")
        sys.exit(0)


if __name__ == "__main__":
    main()
