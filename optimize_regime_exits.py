#!/usr/bin/env python3
"""
OFSV3 Regime Filter Strengthening & Exit Optimization
Tests range regime filters, trend exit parameters, and mean reversion combination
"""

import yaml
import pandas as pd
import numpy as np
import itertools
import sys
sys.path.append('.')

from ofsv3_bot_v2 import OFSV3Engine, BacktestRunner, MarketData, RegimeType


def create_test_config(base_params: dict, overrides: dict) -> str:
    """Create temporary config with overrides"""
    params = yaml.safe_load(yaml.dump(base_params))  # Deep copy

    def deep_update(d, u):
        for k, v in u.items():
            if isinstance(v, dict) and k in d and isinstance(d[k], dict):
                deep_update(d[k], v)
            else:
                d[k] = v

    deep_update(params, overrides)

    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
        yaml.dump(params, f)
        return f.name


def run_backtest_with_params(df: pd.DataFrame, params_path: str, symbol: str = "XAUUSD.s") -> dict:
    """Run backtest and return key metrics"""
    runner = BacktestRunner(params_path, symbol)
    result = runner.run(df)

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
        expectancy = win_rate * avg_win + (1 - win_rate) * avg_loss
    else:
        pf = 0
        avg_win = 0
        avg_loss = 0
        expectancy = 0

    import os
    os.remove(params_path)

    return {
        'total_trades': total_trades,
        'win_rate': win_rate,
        'total_pnl': total_pnl,
        'profit_factor': pf,
        'max_dd_pct': max_dd * 100,
        'final_equity': final_equity,
        'avg_win': avg_win,
        'avg_loss': avg_loss,
        'expectancy': expectancy,
        'return_pct': (final_equity - 50000) / 50000 * 100
    }


def test_trend_exit_optimization(df: pd.DataFrame, base_params: dict) -> pd.DataFrame:
    """Test trend regime exit parameters (TP1, TP2, SL, Trail)"""
    print("\n" + "="*60)
    print("TREND EXIT OPTIMIZATION")
    print("="*60)

    # Current best: TP1=1.5ATR(60%), TP2=4.0ATR(40%), SL=2.0ATR, Trail=3.0ATR
    # Test variations around this

    configs = [
        # (tp1_atr, tp2_atr, sl_atr, trail_atr, tp1_pct, label)
        (1.0, 3.0, 1.5, 2.0, 0.5, "Tight TP1/SL, Small Trail"),
        (1.0, 3.0, 2.0, 2.5, 0.5, "Tight TP1, Wider SL"),
        (1.5, 3.0, 1.5, 2.0, 0.6, "Current TP1, Smaller TP2"),
        (1.5, 3.0, 2.0, 2.5, 0.6, "Current TP1, Trail 2.5"),
        (1.5, 4.0, 1.5, 2.0, 0.6, "Smaller SL"),
        (1.5, 4.0, 1.5, 3.0, 0.6, "Current best (ref)"),
        (1.5, 4.0, 2.0, 2.5, 0.6, "Trail 2.5"),
        (1.5, 4.0, 2.0, 3.0, 0.6, "Current best (ref)"),
        (1.5, 4.0, 2.0, 3.5, 0.6, "Trail 3.5"),
        (1.5, 5.0, 2.0, 3.0, 0.6, "Larger TP2"),
        (2.0, 4.0, 2.0, 3.0, 0.5, "Larger TP1, 50%"),
        (2.0, 5.0, 2.5, 3.5, 0.5, "Wide all"),
        (1.0, 2.5, 1.5, 2.0, 0.7, "Scalping style"),
    ]

    results = []
    for tp1, tp2, sl, trail, tp1_pct, label in configs:
        overrides = {
            'filters': {
                'regime_filters': {
                    'trend_tp_r_multiples': [[tp1, tp1_pct], [tp2, 1 - tp1_pct]],
                    'trend_trailing_atr_mult': trail,
                    'trend_max_hold_bars': 96
                }
            },
            'breakout': {
                'tp_atr_multiplier': tp1,  # For reference
                'sl_atr_multiplier': sl
            }
        }

        temp_path = create_test_config(base_params, overrides)
        result = run_backtest_with_params(df, temp_path)
        results.append({**result, 'label': label,
                       'tp1_atr': tp1, 'tp2_atr': tp2, 'sl_atr': sl, 'trail_atr': trail, 'tp1_pct': tp1_pct})
        print(f"  {label:30s} | Trades: {result['total_trades']:3d} | WR: {result['win_rate']*100:5.1f}% | PF: {result['profit_factor']:.2f} | PnL: ${result['total_pnl']:>8.2f} | DD: {result['max_dd_pct']:5.2f}%")

    return pd.DataFrame(results)


def test_range_regime_filters(df: pd.DataFrame, base_params: dict) -> pd.DataFrame:
    """Test range regime filter parameters (BB, RSI, ADX)"""
    print("\n" + "="*60)
    print("RANGE REGIME FILTER OPTIMIZATION")
    print("="*60)

    configs = [
        # (bb_period, bb_std, rsi_period, rsi_os, rsi_ob, bb_width_min, adx_max, label)
        (20, 2.0, 14, 30, 70, 0.002, 20.0, "Standard BB/RSI"),
        (20, 2.0, 14, 25, 75, 0.002, 20.0, "Wider RSI"),
        (20, 2.0, 14, 35, 65, 0.002, 20.0, "Tighter RSI"),
        (20, 2.5, 14, 30, 70, 0.002, 20.0, "Wider BB"),
        (20, 1.5, 14, 30, 70, 0.002, 20.0, "Tighter BB"),
        (20, 2.0, 14, 30, 70, 0.001, 20.0, "Min BB width 0.1%"),
        (20, 2.0, 14, 30, 70, 0.003, 20.0, "Min BB width 0.3%"),
        (20, 2.0, 14, 30, 70, 0.002, 15.0, "ADX max 15"),
        (20, 2.0, 14, 30, 70, 0.002, 25.0, "ADX max 25"),
        (30, 2.0, 14, 30, 70, 0.002, 20.0, "Longer BB period"),
        (20, 2.0, 7, 30, 70, 0.002, 20.0, "Fast RSI(7)"),
        (20, 2.0, 21, 30, 70, 0.002, 20.0, "Slow RSI(21)"),
    ]

    results = []
    for bb_p, bb_std, rsi_p, rsi_os, rsi_ob, bb_w, adx_max, label in configs:
        overrides = {
            'filters': {
                'regime_filters': {
                    'range_adx_max': adx_max,
                    'range_bb_period': bb_p,
                    'range_bb_std': bb_std,
                    'range_rsi_period': rsi_p,
                    'range_rsi_oversold': rsi_os,
                    'range_rsi_overbought': rsi_ob,
                    'range_bb_width_min_pct': bb_w,
                    'range_atr_stop_mult': 1.0,
                    'range_tp_r_multiples': [[2.5, 1.0]],
                    'range_max_hold_bars': 36
                }
            }
        }

        temp_path = create_test_config(base_params, overrides)
        result = run_backtest_with_params(df, temp_path)
        results.append({**result, 'label': label,
                       'bb_period': bb_p, 'bb_std': bb_std, 'rsi_period': rsi_p,
                       'rsi_os': rsi_os, 'rsi_ob': rsi_ob, 'bb_width': bb_w, 'adx_max': adx_max})
        print(f"  {label:25s} | Trades: {result['total_trades']:3d} | WR: {result['win_rate']*100:5.1f}% | PF: {result['profit_factor']:.2f} | PnL: ${result['total_pnl']:>8.2f} | DD: {result['max_dd_pct']:5.2f}%")

    return pd.DataFrame(results)


def test_mean_reversion_combination(df: pd.DataFrame, base_params: dict) -> pd.DataFrame:
    """Test combining trend + range (mean reversion) regimes"""
    print("\n" + "="*60)
    print("MEAN REVERSION COMBINATION TEST")
    print("="*60)

    # Test enabling range regime with various parameters
    configs = [
        ("Disabled", {'range_adx_max': 0}),  # Disable range
        ("Range Only (BB+RSI)", {'trend_adx_threshold': 100, 'range_adx_max': 20.0}),  # Force range
        ("Trend + Range (Standard)", {'trend_adx_threshold': 30.0, 'range_adx_max': 20.0}),
        ("Trend + Range (Tight Range)", {'trend_adx_threshold': 30.0, 'range_adx_max': 15.0}),
        ("Trend + Range (Wide Range)", {'trend_adx_threshold': 25.0, 'range_adx_max': 25.0}),
        ("Trend + Range (RSI 25/75)", {'trend_adx_threshold': 30.0, 'range_adx_max': 20.0, 'range_rsi_oversold': 25, 'range_rsi_overbought': 75}),
        ("Trend + Range (BB 0.1%)", {'trend_adx_threshold': 30.0, 'range_adx_max': 20.0, 'range_bb_width_min_pct': 0.001}),
    ]

    results = []
    for label, regime_params in configs:
        overrides = {
            'filters': {
                'regime_filters': {
                    **regime_params,
                    'trend_adx_persistence': 25.0,
                    'trend_atr_min': 5.0,
                    'trend_atr_max': 25.0,
                    'trend_trailing_atr_mult': 3.0,
                    'trend_tp_r_multiples': [[1.5, 0.6], [4.0, 0.4]],
                    'trend_max_hold_bars': 96,
                    'range_bb_period': 20,
                    'range_bb_std': 2.0,
                    'range_rsi_period': 14,
                    'range_atr_stop_mult': 1.0,
                    'range_tp_r_multiples': [[2.5, 1.0]],
                    'range_max_hold_bars': 36
                }
            }
        }

        temp_path = create_test_config(base_params, overrides)
        result = run_backtest_with_params(df, temp_path)
        results.append({**result, 'label': label})
        print(f"  {label:30s} | Trades: {result['total_trades']:3d} | WR: {result['win_rate']*100:5.1f}% | PF: {result['profit_factor']:.2f} | PnL: ${result['total_pnl']:>8.2f} | DD: {result['max_dd_pct']:5.2f}%")

    return pd.DataFrame(results)


def test_adx_persistence_atr_filters(df: pd.DataFrame, base_params: dict) -> pd.DataFrame:
    """Test ADX persistence and ATR filters for trend regime"""
    print("\n" + "="*60)
    print("TREND REGIME FILTER OPTIMIZATION (ADX Persistence, ATR)")
    print("="*60)

    configs = [
        (20.0, 3.0, 30.0, "Persist 20, ATR 3-30"),
        (25.0, 5.0, 25.0, "Persist 25, ATR 5-25 (current)"),
        (30.0, 5.0, 25.0, "Persist 30, ATR 5-25"),
        (25.0, 3.0, 30.0, "Persist 25, ATR 3-30"),
        (25.0, 8.0, 20.0, "Persist 25, ATR 8-20"),
        (25.0, 10.0, 20.0, "Persist 25, ATR 10-20 (quiet only)"),
        (0.0, 0.0, 100.0, "No persistence/ATR filter"),
    ]

    results = []
    for persist, atr_min, atr_max, label in configs:
        overrides = {
            'filters': {
                'regime_filters': {
                    'trend_adx_persistence': persist,
                    'trend_atr_min': atr_min,
                    'trend_atr_max': atr_max,
                    'trend_adx_threshold': 30.0,
                    'trend_trailing_atr_mult': 3.0,
                    'trend_tp_r_multiples': [[1.5, 0.6], [4.0, 0.4]],
                    'trend_max_hold_bars': 96
                }
            }
        }

        temp_path = create_test_config(base_params, overrides)
        result = run_backtest_with_params(df, temp_path)
        results.append({**result, 'label': label,
                       'persist': persist, 'atr_min': atr_min, 'atr_max': atr_max})
        print(f"  {label:35s} | Trades: {result['total_trades']:3d} | WR: {result['win_rate']*100:5.1f}% | PF: {result['profit_factor']:.2f} | PnL: ${result['total_pnl']:>8.2f} | DD: {result['max_dd_pct']:5.2f}%")

    return pd.DataFrame(results)


def test_combined_best(df: pd.DataFrame, base_params: dict) -> dict:
    """Test the best combined configuration from all tests"""
    print("\n" + "="*60)
    print("COMBINED BEST CONFIGURATION TEST")
    print("="*60)

    # Based on previous results, combine best parameters
    overrides = {
        'filters': {
            'regime_filters': {
                # Trend regime (optimized)
                'trend_adx_threshold': 30.0,
                'trend_adx_persistence': 25.0,
                'trend_atr_min': 5.0,
                'trend_atr_max': 25.0,
                'trend_trailing_atr_mult': 3.0,
                'trend_tp_r_multiples': [[1.5, 0.6], [4.0, 0.4]],
                'trend_max_hold_bars': 96,
                # Range regime (enabled with optimized params)
                'range_adx_max': 20.0,
                'range_bb_period': 20,
                'range_bb_std': 2.0,
                'range_rsi_period': 14,
                'range_rsi_oversold': 30.0,
                'range_rsi_overbought': 70.0,
                'range_bb_width_min_pct': 0.002,
                'range_atr_stop_mult': 1.0,
                'range_tp_r_multiples': [[2.5, 1.0]],
                'range_max_hold_bars': 36
            }
        },
        'breakout': {
            'tp_atr_multiplier': 1.5,
            'sl_atr_multiplier': 2.0
        }
    }

    temp_path = create_test_config(base_params, overrides)
    result = run_backtest_with_params(df, temp_path)

    print(f"  Combined Best | Trades: {result['total_trades']:3d} | WR: {result['win_rate']*100:5.1f}% | PF: {result['profit_factor']:.2f} | PnL: ${result['total_pnl']:>8.2f} | DD: {result['max_dd_pct']:5.2f}% | Return: {result['return_pct']:.2f}%")

    return result


def run_full_optimization():
    """Run complete optimization suite"""
    # Load data
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    # Load base params
    with open('trading_rules_optimized.yaml', 'r', encoding='utf-8') as f:
        base_params = yaml.safe_load(f)

    print("OFSV3 Regime & Exit Optimization Suite")
    print(f"Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")
    print("="*60)

    # Run all tests
    trend_exit_results = test_trend_exit_optimization(df, base_params)
    range_filter_results = test_range_regime_filters(df, base_params)
    mean_rev_results = test_mean_reversion_combination(df, base_params)
    adx_atr_results = test_adx_persistence_atr_filters(df, base_params)
    combined_result = test_combined_best(df, base_params)

    # Save all results
    trend_exit_results.to_csv('opt_trend_exit_results.csv', index=False)
    range_filter_results.to_csv('opt_range_filter_results.csv', index=False)
    mean_rev_results.to_csv('opt_mean_reversion_results.csv', index=False)
    adx_atr_results.to_csv('opt_adx_atr_results.csv', index=False)

    # Summary
    print("\n" + "="*80)
    print("OPTIMIZATION SUMMARY - TOP 5 BY PROFIT FACTOR")
    print("="*80)

    all_results = []
    for df_res, name in [(trend_exit_results, 'TrendExit'), (range_filter_results, 'RangeFilter'),
                         (mean_rev_results, 'MeanRev'), (adx_atr_results, 'ADX_ATR')]:
        if len(df_res) > 0:
            top5 = df_res.nlargest(5, 'profit_factor')
            for _, r in top5.iterrows():
                all_results.append({
                    'category': name,
                    'label': r['label'],
                    'trades': r['total_trades'],
                    'wr': r['win_rate'],
                    'pf': r['profit_factor'],
                    'pnl': r['total_pnl'],
                    'dd': r['max_dd_pct']
                })

    summary_df = pd.DataFrame(all_results).sort_values('pf', ascending=False).head(10)
    print(f"{'Category':<12} {'Config':<35} {'Trades':>6} {'WR%':>6} {'PF':>6} {'PnL':>10} {'DD%':>6}")
    print("-"*80)
    for _, r in summary_df.iterrows():
        print(f"{r['category']:<12} {r['label']:<35} {r['trades']:>6} {r['wr']*100:>5.1f} {r['pf']:>6.2f} {r['pnl']:>10.2f} {r['dd']:>5.2f}")

    print(f"\n>>> Combined Best: Trades={combined_result['total_trades']}, WR={combined_result['win_rate']*100:.1f}%, PF={combined_result['profit_factor']:.2f}, PnL=${combined_result['total_pnl']:.2f}, DD={combined_result['max_dd_pct']:.2f}%")

    return {
        'trend_exit': trend_exit_results,
        'range_filter': range_filter_results,
        'mean_reversion': mean_rev_results,
        'adx_atr': adx_atr_results,
        'combined': combined_result
    }


if __name__ == "__main__":
    results = run_full_optimization()
    print("\nAll results saved to opt_*.csv files")