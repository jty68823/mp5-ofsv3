#!/usr/bin/env python3
"""
Range Regime Re-enable with Alternative Filters
Test Keltner Channels, Donchian Channels, and volatility-based filters for range regime
"""
import pandas as pd
import numpy as np
import yaml
import sys
from pathlib import Path
sys.path.insert(0, '.')

from ofsv3_bot_v2 import BacktestRunner, IndicatorCalculator, FilterSystem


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


def add_keltner_channels(df, period=20, mult=2.0):
    """Add Keltner Channels (EMA + ATR)"""
    ema = df['close'].ewm(span=period, adjust=False).mean()
    atr = IndicatorCalculator().calculate_atr(df, period=period)
    df['kc_middle'] = ema
    df['kc_upper'] = ema + mult * atr
    df['kc_lower'] = ema - mult * atr
    return df


def add_donchian_channels(df, period=20):
    """Add Donchian Channels (High/Low)"""
    df['dc_upper'] = df['high'].rolling(period).max()
    df['dc_lower'] = df['low'].rolling(period).min()
    df['dc_middle'] = (df['dc_upper'] + df['dc_lower']) / 2
    return df


def add_bollinger_bands(df, period=20, mult=2.0):
    """Add Bollinger Bands"""
    sma = df['close'].rolling(period).mean()
    std = df['close'].rolling(period).std()
    df['bb_middle'] = sma
    df['bb_upper'] = sma + mult * std
    df['bb_lower'] = sma - mult * std
    df['bb_width'] = (df['bb_upper'] - df['bb_lower']) / df['bb_middle']
    return df


def create_range_config(params: dict, base_yaml='trading_rules_optimized.yaml'):
    """Create YAML config with range regime enabled and alternative filters"""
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

    # Range regime with alternative filters
    range_type = params.get('range_type', 'keltner')
    config['filters']['regime_filters']['range_type'] = range_type

    if range_type == 'keltner':
        config['filters']['regime_filters']['range_kc_period'] = params.get('kc_period', 20)
        config['filters']['regime_filters']['range_kc_mult'] = params.get('kc_mult', 2.0)
        config['filters']['regime_filters']['range_rsi_period'] = params.get('rsi_period', 14)
        config['filters']['regime_filters']['range_rsi_oversold'] = params.get('rsi_os', 30.0)
        config['filters']['regime_filters']['range_rsi_overbought'] = params.get('rsi_ob', 70.0)
        config['filters']['regime_filters']['range_adx_max'] = params.get('adx_max', 20.0)
        config['filters']['regime_filters']['range_tp_r_multiples'] = [[params.get('tp_atr', 1.5), 1.0]]
        config['filters']['regime_filters']['range_sl_atr'] = params.get('sl_atr', 1.0)
        config['filters']['regime_filters']['range_max_hold'] = params.get('max_hold', 12)

    elif range_type == 'donchian':
        config['filters']['regime_filters']['range_dc_period'] = params.get('dc_period', 20)
        config['filters']['regime_filters']['range_rsi_period'] = params.get('rsi_period', 14)
        config['filters']['regime_filters']['range_rsi_oversold'] = params.get('rsi_os', 30.0)
        config['filters']['regime_filters']['range_rsi_overbought'] = params.get('rsi_ob', 70.0)
        config['filters']['regime_filters']['range_adx_max'] = params.get('adx_max', 20.0)
        config['filters']['regime_filters']['range_tp_r_multiples'] = [[params.get('tp_atr', 1.5), 1.0]]
        config['filters']['regime_filters']['range_sl_atr'] = params.get('sl_atr', 1.0)
        config['filters']['regime_filters']['range_max_hold'] = params.get('max_hold', 12)

    elif range_type == 'bb_rsi':
        config['filters']['regime_filters']['range_bb_period'] = params.get('bb_period', 20)
        config['filters']['regime_filters']['range_bb_mult'] = params.get('bb_mult', 2.0)
        config['filters']['regime_filters']['range_bb_width_min_pct'] = params.get('bb_width_min', 0.002)
        config['filters']['regime_filters']['range_rsi_period'] = params.get('rsi_period', 14)
        config['filters']['regime_filters']['range_rsi_oversold'] = params.get('rsi_os', 30.0)
        config['filters']['regime_filters']['range_rsi_overbought'] = params.get('rsi_ob', 70.0)
        config['filters']['regime_filters']['range_adx_max'] = params.get('adx_max', 20.0)
        config['filters']['regime_filters']['range_tp_r_multiples'] = [[params.get('tp_atr', 1.5), 1.0]]
        config['filters']['regime_filters']['range_sl_atr'] = params.get('sl_atr', 1.0)
        config['filters']['regime_filters']['range_max_hold'] = params.get('max_hold', 12)

    elif range_type == 'volatility':
        # Pure volatility-based: narrow ATR range + mean reversion
        config['filters']['regime_filters']['range_atr_min'] = params.get('atr_min', 3.0)
        config['filters']['regime_filters']['range_atr_max'] = params.get('atr_max', 15.0)
        config['filters']['regime_filters']['range_rsi_period'] = params.get('rsi_period', 14)
        config['filters']['regime_filters']['range_rsi_oversold'] = params.get('rsi_os', 35.0)
        config['filters']['regime_filters']['range_rsi_overbought'] = params.get('rsi_ob', 65.0)
        config['filters']['regime_filters']['range_adx_max'] = params.get('adx_max', 25.0)
        config['filters']['regime_filters']['range_tp_r_multiples'] = [[params.get('tp_atr', 1.0), 0.5], [params.get('tp2_atr', 2.0), 0.5]]
        config['filters']['regime_filters']['range_sl_atr'] = params.get('sl_atr', 1.0)
        config['filters']['regime_filters']['range_max_hold'] = params.get('max_hold', 24)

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


def test_range_regimes():
    """Test various range regime configurations"""
    df = load_data('M15')
    print(f"M15 Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")

    # Test configurations
    configs = [
        # Keltner Channel variations
        {'range_type': 'keltner', 'kc_period': 20, 'kc_mult': 2.0, 'rsi_period': 14, 'rsi_os': 30, 'rsi_ob': 70, 'adx_max': 20, 'tp_atr': 1.5, 'sl_atr': 1.0, 'max_hold': 12, 'label': 'Range_KC_Std'},
        {'range_type': 'keltner', 'kc_period': 20, 'kc_mult': 1.5, 'rsi_period': 14, 'rsi_os': 35, 'rsi_ob': 65, 'adx_max': 20, 'tp_atr': 1.0, 'sl_atr': 0.8, 'max_hold': 12, 'label': 'Range_KC_Tight'},
        {'range_type': 'keltner', 'kc_period': 20, 'kc_mult': 2.5, 'rsi_period': 14, 'rsi_os': 25, 'rsi_ob': 75, 'adx_max': 20, 'tp_atr': 2.0, 'sl_atr': 1.5, 'max_hold': 16, 'label': 'Range_KC_Wide'},
        {'range_type': 'keltner', 'kc_period': 10, 'kc_mult': 2.0, 'rsi_period': 14, 'rsi_os': 30, 'rsi_ob': 70, 'adx_max': 25, 'tp_atr': 1.5, 'sl_atr': 1.0, 'max_hold': 8, 'label': 'Range_KC_Fast'},

        # Donchian Channel variations
        {'range_type': 'donchian', 'dc_period': 20, 'rsi_period': 14, 'rsi_os': 30, 'rsi_ob': 70, 'adx_max': 20, 'tp_atr': 1.5, 'sl_atr': 1.0, 'max_hold': 12, 'label': 'Range_DC_Std'},
        {'range_type': 'donchian', 'dc_period': 10, 'rsi_period': 14, 'rsi_os': 35, 'rsi_ob': 65, 'adx_max': 25, 'tp_atr': 1.0, 'sl_atr': 0.8, 'max_hold': 8, 'label': 'Range_DC_Fast'},
        {'range_type': 'donchian', 'dc_period': 30, 'rsi_period': 14, 'rsi_os': 25, 'rsi_ob': 75, 'adx_max': 15, 'tp_atr': 2.0, 'sl_atr': 1.5, 'max_hold': 16, 'label': 'Range_DC_Slow'},

        # Bollinger Band + RSI variations (original but relaxed)
        {'range_type': 'bb_rsi', 'bb_period': 20, 'bb_mult': 2.0, 'bb_width_min': 0.001, 'rsi_period': 14, 'rsi_os': 30, 'rsi_ob': 70, 'adx_max': 20, 'tp_atr': 1.5, 'sl_atr': 1.0, 'max_hold': 12, 'label': 'Range_BB_Std'},
        {'range_type': 'bb_rsi', 'bb_period': 20, 'bb_mult': 1.5, 'bb_width_min': 0.0005, 'rsi_period': 14, 'rsi_os': 35, 'rsi_ob': 65, 'adx_max': 25, 'tp_atr': 1.0, 'sl_atr': 0.8, 'max_hold': 12, 'label': 'Range_BB_Tight'},
        {'range_type': 'bb_rsi', 'bb_period': 20, 'bb_mult': 2.5, 'bb_width_min': 0.0002, 'rsi_period': 14, 'rsi_os': 25, 'rsi_ob': 75, 'adx_max': 20, 'tp_atr': 2.0, 'sl_atr': 1.5, 'max_hold': 16, 'label': 'Range_BB_Wide'},

        # Volatility-based (ATR range + RSI)
        {'range_type': 'volatility', 'atr_min': 3.0, 'atr_max': 15.0, 'rsi_period': 14, 'rsi_os': 35, 'rsi_ob': 65, 'adx_max': 25, 'tp_atr': 1.0, 'tp2_atr': 2.0, 'sl_atr': 1.0, 'max_hold': 24, 'label': 'Range_Vol_Std'},
        {'range_type': 'volatility', 'atr_min': 2.0, 'atr_max': 12.0, 'rsi_period': 14, 'rsi_os': 40, 'rsi_ob': 60, 'adx_max': 25, 'tp_atr': 0.8, 'tp2_atr': 1.5, 'sl_atr': 0.8, 'max_hold': 12, 'label': 'Range_Vol_Tight'},
        {'range_type': 'volatility', 'atr_min': 4.0, 'atr_max': 20.0, 'rsi_period': 14, 'rsi_os': 30, 'rsi_ob': 70, 'adx_max': 25, 'tp_atr': 1.5, 'tp2_atr': 3.0, 'sl_atr': 1.5, 'max_hold': 36, 'label': 'Range_Vol_Wide'},
    ]

    results = []

    for p in configs:
        label = p.pop('label')
        config = create_range_config(p)

        try:
            result = run_backtest(config, df)
            trades_df = result['trades']
            if len(trades_df) > 0:
                wins = trades_df[trades_df['pnl'] > 0]
                losses = trades_df[trades_df['pnl'] <= 0]
                pf = abs(wins['pnl'].sum() / losses['pnl'].sum()) if losses['pnl'].sum() != 0 else float('inf')
                expectancy = trades_df['pnl'].mean()

                # Count range vs trend trades
                range_trades = trades_df[trades_df['regime'] == 'range'] if 'regime' in trades_df.columns else pd.DataFrame()
                trend_trades = trades_df[trades_df['regime'] == 'trend'] if 'regime' in trades_df.columns else pd.DataFrame()
            else:
                pf = 0
                expectancy = 0
                range_trades = pd.DataFrame()
                trend_trades = pd.DataFrame()

            results.append({
                'label': label,
                'trades': result['total_trades'],
                'wr': result['win_rate'] * 100,
                'pf': pf,
                'pnl': result['total_pnl'],
                'max_dd': result['max_drawdown'] * 100,
                'expectancy': expectancy,
                'range_trades': len(range_trades),
                'trend_trades': len(trend_trades),
            })
            print(f"{label}: Total={result['total_trades']}, Range={len(range_trades)}, Trend={len(trend_trades)}, WR={result['win_rate']*100:.1f}%, PF={pf:.2f}, PnL={result['total_pnl']:.2f}, DD={result['max_drawdown']*100:.2f}%")
        except Exception as e:
            print(f"{label}: ERROR - {e}")
            results.append({'label': label, 'error': str(e)})

    # Save results
    df_results = pd.DataFrame(results)
    df_results.to_csv('range_regime_results.csv', index=False)
    print("\nResults saved to range_regime_results.csv")

    # Show best
    valid = df_results[df_results['trades'] > 0].sort_values('pf', ascending=False)
    if len(valid) > 0:
        print("\n=== TOP 5 by Profit Factor ===")
        print(valid.head(5)[['label', 'trades', 'range_trades', 'trend_trades', 'wr', 'pf', 'pnl', 'max_dd']].to_string())

    return df_results


if __name__ == "__main__":
    test_range_regimes()