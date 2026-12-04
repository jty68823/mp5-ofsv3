#!/usr/bin/env python3
"""
Walk-Forward Test for Range Regime (DC_Fast)
Validate the best range regime configuration out-of-sample
"""
import pandas as pd
import numpy as np
import yaml
import sys
from pathlib import Path
sys.path.insert(0, '.')

from ofsv3_bot_v2 import BacktestRunner


def load_data(timeframe='M15'):
    """Load and resample data"""
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    if timeframe != 'M15':
        if timeframe == 'H1':
            rule = '1h'
        elif timeframe == 'H4':
            rule = '4h'
        elif timeframe == 'M5':
            rule = '5min'
        else:
            rule = '15min'
        df = df.resample(rule).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }).dropna()

    return df


def create_dc_fast_config(base_yaml='trading_rules_optimized.yaml'):
    """Create YAML config with DC_Fast range regime"""
    with open(base_yaml, 'r') as f:
        config = yaml.safe_load(f)

    # Base trend params (Phase 8h optimized)
    config['breakout']['breakout_length'] = 100
    config['breakout']['adx_threshold'] = 30.0
    config['breakout']['atr_period'] = 14
    config['breakout']['tp_atr_multiplier'] = 1.0
    config['breakout']['sl_atr_multiplier'] = 1.5

    config['filters']['volume_filter']['condition'] = "volume > avg_volume * 1.3"
    config['filters']['vp_filter']['touch_threshold_pct'] = 0.3
    config['filters']['emotion_filter']['extreme_fear_threshold'] = 25
    config['filters']['emotion_filter']['extreme_greed_threshold'] = 75

    config['filters']['regime_filters']['trend_adx_threshold'] = 30.0
    config['filters']['regime_filters']['trend_adx_persistence'] = 25.0
    config['filters']['regime_filters']['trend_atr_min'] = 5.0
    config['filters']['regime_filters']['trend_atr_max'] = 25.0
    config['filters']['regime_filters']['trend_trailing_atr_mult'] = 2.0
    config['filters']['regime_filters']['trend_tp_r_multiples'] = [[1.0, 0.5], [3.0, 0.5]]
    config['filters']['regime_filters']['trend_max_hold_bars'] = 96

    # Range regime: Donchian Fast (best performer)
    config['filters']['regime_filters']['range_type'] = 'donchian'
    config['filters']['regime_filters']['range_dc_period'] = 10
    config['filters']['regime_filters']['range_rsi_period'] = 14
    config['filters']['regime_filters']['range_rsi_oversold'] = 35.0
    config['filters']['regime_filters']['range_rsi_overbought'] = 65.0
    config['filters']['regime_filters']['range_adx_max'] = 25.0
    config['filters']['regime_filters']['range_tp_r_multiples'] = [[1.0, 1.0]]
    config['filters']['regime_filters']['range_sl_atr'] = 1.0
    config['filters']['regime_filters']['range_max_hold'] = 8

    return config


def run_backtest(config_dict, df):
    """Run backtest with given config"""
    import tempfile
    import yaml

    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        yaml.dump(config_dict, f)
        config_path = f.name

    try:
        runner = BacktestRunner(config_path, 'XAUUSD.s')
        result = runner.run(df)
        return result
    finally:
        Path(config_path).unlink()


def walkforward_test():
    """Run walk-forward test on DC_Fast config"""
    df = load_data('M15')
    print(f"M15 Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")

    config = create_dc_fast_config()

    # Rolling walk-forward: 6M train, 2M test, 2M step
    train_months = 6
    test_months = 2
    step_months = 2

    results = []

    start_idx = 0
    total_bars = len(df)
    bars_per_month = total_bars / 10.5  # ~10.5 months of data
    train_bars = int(train_months * bars_per_month)
    test_bars = int(test_months * bars_per_month)
    step_bars = int(step_months * bars_per_month)

    window = 1
    while start_idx + train_bars + test_bars <= total_bars:
        train_end = start_idx + train_bars
        test_end = train_end + test_bars

        train_df = df.iloc[start_idx:train_end]
        test_df = df.iloc[train_end:test_end]

        print(f"\nWindow {window}: Train={train_df.index[0]} to {train_df.index[-1]}, Test={test_df.index[0]} to {test_df.index[-1]}")

        # Run on test data
        result = run_backtest(config, test_df)
        trades_df = result['trades']

        if len(trades_df) > 0:
            wins = trades_df[trades_df['pnl'] > 0]
            losses = trades_df[trades_df['pnl'] <= 0]
            pf = abs(wins['pnl'].sum() / losses['pnl'].sum()) if losses['pnl'].sum() != 0 else float('inf')
            expectancy = trades_df['pnl'].mean()

            range_trades = len(trades_df[trades_df['regime'] == 'range']) if 'regime' in trades_df.columns else 0
            trend_trades = len(trades_df[trades_df['regime'] == 'trend']) if 'regime' in trades_df.columns else 0
        else:
            pf = 0
            expectancy = 0
            range_trades = 0
            trend_trades = 0

        results.append({
            'window': window,
            'train_start': train_df.index[0],
            'train_end': train_df.index[-1],
            'test_start': test_df.index[0],
            'test_end': test_df.index[-1],
            'trades': result['total_trades'],
            'range_trades': range_trades,
            'trend_trades': trend_trades,
            'wr': result['win_rate'] * 100,
            'pf': pf,
            'pnl': result['total_pnl'],
            'max_dd': result['max_drawdown'] * 100,
            'expectancy': expectancy,
        })

        print(f"  Trades={result['total_trades']} (Range={range_trades}, Trend={trend_trades}), WR={result['win_rate']*100:.1f}%, PF={pf:.2f}, PnL={result['total_pnl']:.2f}, DD={result['max_drawdown']*100:.2f}%")

        start_idx += step_bars
        window += 1

    # Summary
    df_results = pd.DataFrame(results)
    df_results.to_csv('walkforward_dc_fast_results.csv', index=False)

    print("\n=== WALK-FORWARD SUMMARY ===")
    print(f"Windows: {len(results)}")
    profitable = df_results[df_results['pnl'] > 0]
    print(f"Profitable windows: {len(profitable)}/{len(results)} ({len(profitable)/len(results)*100:.0f}%)")
    print(f"Avg PF: {df_results['pf'].mean():.2f}")
    print(f"Avg WR: {df_results['wr'].mean():.1f}%")
    print(f"Total PnL: {df_results['pnl'].sum():.2f}")
    print(f"Avg DD: {df_results['max_dd'].mean():.2f}%")
    print(f"Total Trades: {df_results['trades'].sum()} (Range: {df_results['range_trades'].sum()}, Trend: {df_results['trend_trades'].sum()})")

    print("\nResults saved to walkforward_dc_fast_results.csv")
    return df_results


if __name__ == "__main__":
    walkforward_test()