#!/usr/bin/env python3
"""
Multi-timeframe test for OFSV3
Resamples M15 data to M5, H1, H4 and tests parameter stability
"""

import yaml
import pandas as pd
import numpy as np
import sys
sys.path.append('.')

from ofsv3_bot_v2 import OFSV3Engine, BacktestRunner, MarketData, RegimeType

def resample_ohlcv(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Resample OHLCV data to target timeframe"""
    rule_map = {
        'M5': '5min',
        'M15': '15min',
        'H1': '1h',
        'H4': '4h',
        'D1': '1d'
    }
    rule = rule_map.get(timeframe, '15min')

    df = df.copy()
    df.index = pd.to_datetime(df.index)

    resampled = df.resample(rule).agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
        'avg_spread_points': 'mean'
    }).dropna()

    return resampled


def prepare_indicators(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Calculate all indicators for the dataframe"""
    from ofsv3_bot_v2 import IndicatorCalculator

    # Create a dummy engine to use its indicator calculator
    engine = OFSV3Engine("trading_rules_optimized.yaml", "XAUUSD.s")
    return engine.prepare_data(df)


def run_mtf_test(
    df_m15: pd.DataFrame,
    params_path: str,
    timeframes: list = ['M5', 'M15', 'H1', 'H4'],
    symbol: str = "XAUUSD.s"
) -> dict:
    """Run backtest on multiple timeframes"""

    results = {}

    for tf in timeframes:
        print(f"\n=== Testing {tf} ===")

        if tf == 'M15':
            df = df_m15.copy()
        else:
            df = resample_ohlcv(df_m15, tf)

        print(f"  Bars: {len(df)}, Period: {df.index[0]} to {df.index[-1]}")

        if len(df) < 1000:
            print(f"  Skipping: insufficient data ({len(df)} bars)")
            continue

        # Prepare indicators
        df = prepare_indicators(df, {})

        # Adjust parameters for timeframe
        # Load base params and adjust
        with open(params_path, 'r', encoding='utf-8') as f:
            params = yaml.safe_load(f)

        # Timeframe-specific adjustments
        if tf == 'M5':
            # M5: shorter lookbacks, tighter filters
            params['breakout']['breakout_length'] = 50  # 50 * 5min = 250min ~ 4hrs
            params['breakout']['adx_threshold'] = 25.0
            params['filters']['regime_filters']['trend_adx_threshold'] = 25.0
            params['filters']['regime_filters']['trend_adx_persistence'] = 20.0
            params['filters']['volume_filter']['condition'] = "volume > avg_volume * 1.2"
            params['filters']['vp_filter']['touch_threshold_pct'] = 0.2
            params['session']['trend_check_interval_min'] = 5
        elif tf == 'H1':
            # H1: longer lookbacks, wider filters
            params['breakout']['breakout_length'] = 40  # 40 * 1hr = 40hrs
            params['breakout']['adx_threshold'] = 30.0
            params['filters']['regime_filters']['trend_adx_threshold'] = 30.0
            params['filters']['regime_filters']['trend_adx_persistence'] = 25.0
            params['filters']['volume_filter']['condition'] = "volume > avg_volume * 1.3"
            params['filters']['vp_filter']['touch_threshold_pct'] = 0.4
            params['session']['trend_check_interval_min'] = 60
        elif tf == 'H4':
            # H4: even longer
            params['breakout']['breakout_length'] = 30  # 30 * 4hr = 120hrs
            params['breakout']['adx_threshold'] = 30.0
            params['filters']['regime_filters']['trend_adx_threshold'] = 30.0
            params['filters']['regime_filters']['trend_adx_persistence'] = 25.0
            params['session']['trend_check_interval_min'] = 240

        # Save temp params
        temp_params_path = f"temp_params_{tf}.yaml"
        with open(temp_params_path, 'w', encoding='utf-8') as f:
            yaml.dump(params, f)

        # Run backtest
        runner = BacktestRunner(temp_params_path, symbol)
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

        results[tf] = {
            'bars': len(df),
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'profit_factor': pf,
            'max_dd_pct': max_dd * 100,
            'final_equity': final_equity,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'expectancy': expectancy,
            'trades_per_month': total_trades / (len(df) * pd.Timedelta(minutes=15 if tf == 'M15' else (5 if tf == 'M5' else 60 if tf == 'H1' else 240)) / pd.Timedelta(days=30)) if total_trades > 0 else 0
        }

        print(f"  Trades: {total_trades}, WR: {win_rate*100:.1f}%, PF: {pf:.2f}, PnL: ${total_pnl:.2f}, MaxDD: {max_dd*100:.2f}%")

        # Save trades
        if len(trades) > 0:
            trades.to_csv(f'trades_{tf}.csv', index=False)

        import os
        os.remove(temp_params_path)

    return results


if __name__ == "__main__":
    # Load M15 data
    df_m15 = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df_m15.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    print(f"Base M15 Data: {df_m15.shape}, {df_m15.index[0]} to {df_m15.index[-1]}")

    results = run_mtf_test(df_m15, "trading_rules_optimized.yaml")

    # Summary table
    print("\n" + "="*80)
    print("MULTI-TIMEFRAME RESULTS SUMMARY")
    print("="*80)
    print(f"{'TF':<6} {'Bars':>7} {'Trades':>7} {'WR%':>6} {'PF':>6} {'PnL':>10} {'MaxDD%':>7} {'Expect':>8} {'Trades/Mo':>9}")
    print("-"*80)

    for tf, r in results.items():
        print(f"{tf:<6} {r['bars']:>7} {r['total_trades']:>7} {r['win_rate']*100:>5.1f} {r['profit_factor']:>6.2f} {r['total_pnl']:>10.2f} {r['max_dd_pct']:>6.2f} {r['expectancy']:>8.2f} {r['trades_per_month']:>9.1f}")

    # Save results
    pd.DataFrame(results).T.to_csv('multitimeframe_results.csv')
    print("\nResults saved to multitimeframe_results.csv")