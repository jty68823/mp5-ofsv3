#!/usr/bin/env python3
"""
H4 Timeframe Parameter Optimization
Find optimal parameters for H4 timeframe using Phase 8h logic
"""
import pandas as pd
import numpy as np
import yaml
from pathlib import Path
import sys
sys.path.insert(0, '.')

from ofsv3_bot_v2 import BacktestRunner, IndicatorCalculator, FilterSystem


def load_data(timeframe='H4'):
    """Load and resample data"""
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    if timeframe == 'H4':
        df = df.resample('4h').agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }).dropna()
    elif timeframe == 'H1':
        df = df.resample('1h').agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }).dropna()

    return df


def create_h4_config(params: dict, base_yaml='trading_rules_optimized.yaml'):
    """Create YAML config for H4 testing"""
    with open(base_yaml, 'r') as f:
        config = yaml.safe_load(f)

    # Update with H4-specific parameters
    config['breakout']['breakout_length'] = params.get('breakout_length', 30)
    config['breakout']['adx_threshold'] = params.get('adx_threshold', 25.0)
    config['breakout']['atr_period'] = params.get('atr_period', 14)
    config['breakout']['tp_atr_multiplier'] = params.get('tp1_atr', 1.0)
    config['breakout']['sl_atr_multiplier'] = params.get('sl_atr', 1.5)

    config['filters']['volume_filter']['condition'] = f"volume > avg_volume * {params.get('vol_mult', 1.2)}"
    config['filters']['vp_filter']['touch_threshold_pct'] = params.get('vp_touch', 0.5)
    config['filters']['emotion_filter']['extreme_fear_threshold'] = params.get('mfi_low', 25)
    config['filters']['emotion_filter']['extreme_greed_threshold'] = params.get('mfi_high', 75)

    config['filters']['regime_filters']['trend_adx_threshold'] = params.get('adx_threshold', 25.0)
    config['filters']['regime_filters']['trend_adx_persistence'] = params.get('adx_persistence', 20.0)
    config['filters']['regime_filters']['trend_atr_min'] = params.get('atr_min', 3.0)
    config['filters']['regime_filters']['trend_atr_max'] = params.get('atr_max', 100.0)
    config['filters']['regime_filters']['trend_trailing_atr_mult'] = params.get('trail_atr', 2.0)
    config['filters']['regime_filters']['trend_tp_r_multiples'] = [[params.get('tp1_atr', 1.0), 0.5], [params.get('tp2_atr', 3.0), 0.5]]
    config['filters']['regime_filters']['trend_max_hold_bars'] = params.get('max_hold', 48)

    config['session']['trend_check_interval_min'] = 240  # H4 = 240 min
    config['session']['val_position_timeframe'] = "H4"
    config['backtest']['timeframe'] = "H4"

    # Range regime (disabled by default)
    config['filters']['regime_filters']['range_adx_max'] = params.get('range_adx_max', 20.0)
    config['filters']['regime_filters']['range_bb_width_min_pct'] = params.get('bb_width_min', 0.002)
    config['filters']['regime_filters']['range_rsi_oversold'] = params.get('rsi_os', 30.0)
    config['filters']['regime_filters']['range_rsi_overbought'] = params.get('rsi_ob', 70.0)
    config['filters']['regime_filters']['range_atr_stop_mult'] = params.get('range_sl_atr', 1.0)
    config['filters']['regime_filters']['range_tp_r_multiples'] = [[params.get('range_tp_atr', 2.5), 1.0]]
    config['filters']['regime_filters']['range_max_hold_bars'] = params.get('range_max_hold', 12)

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


def test_h4_params():
    """Test various H4 parameter combinations"""
    df = load_data('H4')
    print(f"H4 Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")

    # Parameter grid for H4
    param_grid = [
        # (breakout_length, adx_threshold, vol_mult, vp_touch, tp1_atr, tp2_atr, sl_atr, trail_atr, max_hold, label)
        (30, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 48, "H4_Base"),
        (20, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 36, "H4_ShortBO"),
        (50, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 72, "H4_LongBO"),
        (30, 20.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 48, "H4_LowADX"),
        (30, 30.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 48, "H4_HighADX"),
        (30, 25.0, 1.1, 0.3, 1.0, 3.0, 1.5, 2.0, 48, "H4_LooseFilters"),
        (30, 25.0, 1.3, 0.7, 1.0, 3.0, 1.5, 2.0, 48, "H4_TightFilters"),
        (30, 25.0, 1.2, 0.5, 1.5, 4.0, 2.0, 3.0, 48, "H4_WiderTP"),
        (30, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 24, "H4_ShortHold"),
        (30, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 96, "H4_LongHold"),
        # Test with range regime enabled
        (30, 25.0, 1.2, 0.5, 1.0, 3.0, 1.5, 2.0, 48, "H4_WithRange"),
    ]

    results = []

    for params in param_grid:
        bl, adx, vol, vp, tp1, tp2, sl, trail, hold, label = params

        p = {
            'breakout_length': bl,
            'adx_threshold': adx,
            'vol_mult': vol,
            'vp_touch': vp,
            'tp1_atr': tp1,
            'tp2_atr': tp2,
            'sl_atr': sl,
            'trail_atr': trail,
            'max_hold': hold,
        }

        if 'WithRange' in label:
            p['range_adx_max'] = 20.0
            p['bb_width_min'] = 0.002
            p['rsi_os'] = 30.0
            p['rsi_ob'] = 70.0
            p['range_sl_atr'] = 1.0
            p['range_tp_atr'] = 2.5
            p['range_max_hold'] = 12

        config = create_h4_config(p)

        try:
            result = run_backtest(config, df)
            trades_df = result['trades']
            if len(trades_df) > 0:
                wins = trades_df[trades_df['pnl'] > 0]
                losses = trades_df[trades_df['pnl'] <= 0]
                pf = abs(wins['pnl'].sum() / losses['pnl'].sum()) if losses['pnl'].sum() != 0 else float('inf')
                expectancy = trades_df['pnl'].mean()
            else:
                pf = 0
                expectancy = 0

            results.append({
                'label': label,
                'trades': result['total_trades'],
                'wr': result['win_rate'] * 100,
                'pf': pf,
                'pnl': result['total_pnl'],
                'max_dd': result['max_drawdown'] * 100,
                'expectancy': expectancy,
            })
            print(f"{label}: Trades={result['total_trades']}, WR={result['win_rate']*100:.1f}%, PF={pf:.2f}, PnL={result['total_pnl']:.2f}, DD={result['max_drawdown']*100:.2f}%")
        except Exception as e:
            print(f"{label}: ERROR - {e}")
            results.append({'label': label, 'error': str(e)})

    # Save results
    df_results = pd.DataFrame(results)
    df_results.to_csv('h4_optimization_results.csv', index=False)
    print("\nResults saved to h4_optimization_results.csv")

    # Show best
    valid = df_results[df_results['trades'] > 0].sort_values('pf', ascending=False)
    if len(valid) > 0:
        print("\n=== TOP 5 by Profit Factor ===")
        print(valid.head(5)[['label', 'trades', 'wr', 'pf', 'pnl', 'max_dd']].to_string())

    return df_results


if __name__ == "__main__":
    test_h4_params()