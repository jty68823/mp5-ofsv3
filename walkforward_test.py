#!/usr/bin/env python3
"""
Walk-Forward Validation for OFSV3
Tests parameter stability across time windows
"""

import yaml
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sys
sys.path.append('.')

from ofsv3_bot_v2 import OFSV3Engine, BacktestRunner, MarketData, RegimeType

def run_walkforward(
    df: pd.DataFrame,
    params_path: str,
    symbol: str = "XAUUSD.s",
    train_months: int = 6,
    test_months: int = 2,
    step_months: int = 2,
    min_train_bars: int = 5000
) -> pd.DataFrame:
    """
    Walk-forward analysis:
    - Train on N months, test on next M months
    - Slide by S months
    - Return performance per window
    """
    df = df.copy()
    df.index = pd.to_datetime(df.index)

    start_date = df.index.min()
    end_date = df.index.max()

    results = []
    current_train_start = start_date

    while True:
        train_end = current_train_start + timedelta(days=train_months * 30)
        test_start = train_end
        test_end = test_start + timedelta(days=test_months * 30)

        if test_end > end_date:
            break

        train_df = df[(df.index >= current_train_start) & (df.index < train_end)]
        test_df = df[(df.index >= test_start) & (df.index < test_end)]

        if len(train_df) < min_train_bars or len(test_df) < 500:
            current_train_start += timedelta(days=step_months * 30)
            continue

        # Run backtest on test period
        runner = BacktestRunner(params_path, symbol)
        result = runner.run(test_df)

        trades = result['trades']
        total_trades = result['total_trades']
        win_rate = result['win_rate']
        total_pnl = result['total_pnl']
        max_dd = result['max_drawdown']
        final_equity = result['final_equity']

        # Calculate profit factor
        if len(trades) > 0:
            gross_profit = trades[trades['pnl'] > 0]['pnl'].sum()
            gross_loss = abs(trades[trades['pnl'] < 0]['pnl'].sum())
            pf = gross_profit / gross_loss if gross_loss > 0 else 999
            avg_win = trades[trades['pnl'] > 0]['pnl'].mean() if len(trades[trades['pnl'] > 0]) > 0 else 0
            avg_loss = trades[trades['pnl'] < 0]['pnl'].mean() if len(trades[trades['pnl'] < 0]) > 0 else 0
        else:
            pf = 0
            avg_win = 0
            avg_loss = 0

        results.append({
            'train_start': current_train_start,
            'train_end': train_end,
            'test_start': test_start,
            'test_end': test_end,
            'train_bars': len(train_df),
            'test_bars': len(test_df),
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'profit_factor': pf,
            'max_dd_pct': max_dd * 100,
            'final_equity': final_equity,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'expectancy': win_rate * avg_win + (1 - win_rate) * avg_loss
        })

        current_train_start += timedelta(days=step_months * 30)

    return pd.DataFrame(results)


def run_anchored_walkforward(
    df: pd.DataFrame,
    params_path: str,
    symbol: str = "XAUUSD.s",
    initial_train_months: int = 6,
    test_months: int = 1,
    step_months: int = 1
) -> pd.DataFrame:
    """
    Anchored walk-forward (expanding window):
    - Train from start to current, test next period
    - Training window expands
    """
    df = df.copy()
    df.index = pd.to_datetime(df.index)

    start_date = df.index.min()
    end_date = df.index.max()

    results = []
    train_end = start_date + timedelta(days=initial_train_months * 30)

    while True:
        test_start = train_end
        test_end = test_start + timedelta(days=test_months * 30)

        if test_end > end_date:
            break

        train_df = df[(df.index >= start_date) & (df.index < train_end)]
        test_df = df[(df.index >= test_start) & (df.index < test_end)]

        if len(train_df) < 5000 or len(test_df) < 500:
            train_end += timedelta(days=step_months * 30)
            continue

        runner = BacktestRunner(params_path, symbol)
        result = runner.run(test_df)

        trades = result['trades']
        total_trades = result['total_trades']
        win_rate = result['win_rate']
        total_pnl = result['total_pnl']
        max_dd = result['max_drawdown']
        final_equity = result['final_equity']

        if len(trades) > 0:
            gross_profit = trades[trades['pnl'] > 0]['pnl'].sum()
            gross_loss = abs(trades[trades['pnl'] < 0]['pnl'].sum())
            pf = gross_profit / gross_loss if gross_loss > 0 else 999
            avg_win = trades[trades['pnl'] > 0]['pnl'].mean() if len(trades[trades['pnl'] > 0]) > 0 else 0
            avg_loss = trades[trades['pnl'] < 0]['pnl'].mean() if len(trades[trades['pnl'] < 0]) > 0 else 0
        else:
            pf = 0
            avg_win = 0
            avg_loss = 0

        results.append({
            'train_start': start_date,
            'train_end': train_end,
            'test_start': test_start,
            'test_end': test_end,
            'train_bars': len(train_df),
            'test_bars': len(test_df),
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'profit_factor': pf,
            'max_dd_pct': max_dd * 100,
            'final_equity': final_equity,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'expectancy': win_rate * avg_win + (1 - win_rate) * avg_loss
        })

        train_end += timedelta(days=step_months * 30)

    return pd.DataFrame(results)


def analyze_stability(wf_results: pd.DataFrame) -> dict:
    """Analyze parameter stability across windows"""
    if len(wf_results) == 0:
        return {}

    return {
        'num_windows': len(wf_results),
        'avg_win_rate': wf_results['win_rate'].mean(),
        'std_win_rate': wf_results['win_rate'].std(),
        'avg_pf': wf_results['profit_factor'].mean(),
        'std_pf': wf_results['profit_factor'].std(),
        'avg_expectancy': wf_results['expectancy'].mean(),
        'std_expectancy': wf_results['expectancy'].std(),
        'avg_max_dd': wf_results['max_dd_pct'].mean(),
        'max_max_dd': wf_results['max_dd_pct'].max(),
        'profitable_windows': (wf_results['total_pnl'] > 0).sum(),
        'profitable_pct': (wf_results['total_pnl'] > 0).mean() * 100,
        'win_rate_consistency': (wf_results['win_rate'] > 0.5).mean() * 100,
        'pf_consistency': (wf_results['profit_factor'] > 1.0).mean() * 100
    }


if __name__ == "__main__":
    # Load data
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    print(f"Data: {df.shape}, {df.index[0]} to {df.index[-1]}")

    params_path = "trading_rules_optimized.yaml"

    # Rolling walk-forward (6M train, 2M test, 2M step)
    print("\n=== ROLLING WALK-FORWARD (6M train, 2M test, 2M step) ===")
    wf_rolling = run_walkforward(df, params_path, train_months=6, test_months=2, step_months=2)
    print(wf_rolling[['test_start', 'test_end', 'total_trades', 'win_rate', 'profit_factor', 'total_pnl', 'max_dd_pct']].to_string())

    stability = analyze_stability(wf_rolling)
    print("\n--- Stability Metrics ---")
    for k, v in stability.items():
        print(f"  {k}: {v:.2f}" if isinstance(v, float) else f"  {k}: {v}")

    # Anchored walk-forward (expanding)
    print("\n=== ANCHORED WALK-FORWARD (6M initial, 1M test, 1M step) ===")
    wf_anchored = run_anchored_walkforward(df, params_path, initial_train_months=6, test_months=1, step_months=1)
    print(wf_anchored[['test_start', 'test_end', 'total_trades', 'win_rate', 'profit_factor', 'total_pnl', 'max_dd_pct']].to_string())

    stability_anchored = analyze_stability(wf_anchored)
    print("\n--- Stability Metrics (Anchored) ---")
    for k, v in stability_anchored.items():
        print(f"  {k}: {v:.2f}" if isinstance(v, float) else f"  {k}: {v}")

    # Save results
    wf_rolling.to_csv('walkforward_rolling_results.csv', index=False)
    wf_anchored.to_csv('walkforward_anchored_results.csv', index=False)
    print("\nResults saved to walkforward_rolling_results.csv and walkforward_anchored_results.csv")