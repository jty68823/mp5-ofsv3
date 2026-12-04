#!/usr/bin/env python3
"""
Final Comprehensive Backtest - Phase 8h Trend + DC_Fast Range
Best combined configuration for production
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


def create_final_config():
    """Create final production config with Phase 8h trend + DC_Fast range"""
    config = {
        'breakout': {
            'breakout_length': 100,
            'adx_length': 14,
            'adx_smoothing': 14,
            'adx_threshold': 30.0,
            'ema_fast': 20,
            'ema_slow': 50,
            'atr_period': 14,
            'tp_atr_multiplier': 1.0,
            'sl_atr_multiplier': 1.5,
            'qty_per_order': 1
        },
        'grid': {
            'atr_multiplier': 1.0,
            'levels_per_side': 3,
            'min_spacing_ticks': 5,
            'reset_on_touch_without_breakout': True,
            'recenter_on_reset': True,
            'enable_nanzin': False
        },
        'lot_sizing': {
            'initial_lot': 0.01,
            'base_lot_per_ref': 0.05,
            'reference_balance': 50000,
            'level_multipliers': [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610],
            'max_levels': 14,
            'margin_cap_fraction': 0.1
        },
        'session': {
            'start_hour': 9,
            'end_hour': 23,
            'timezone': 'GMT+9',
            'exclude_weekends': True,
            'news_filter_mode': 'avoid_high_impact'
        },
        'filters': {
            'combination': 'WEIGHTED',
            'min_filters_required': 2,
            'filter_weights': {'volume': 1.0, 'trend': 1.5, 'vp': 1.0, 'emotion': 1.0},
            'volume_filter': {'enabled': True, 'condition': 'volume > avg_volume * 1.3'},
            'trend_filter': {'enabled': True},
            'vp_filter': {'enabled': True, 'touch_threshold_pct': 0.3},
            'emotion_filter': {'enabled': True, 'extreme_fear_threshold': 25, 'extreme_greed_threshold': 75},
            'regime_filters': {
                # Trend regime
                'trend_adx_threshold': 30.0,
                'trend_adx_persistence': 25.0,
                'trend_atr_min': 5.0,
                'trend_atr_max': 25.0,
                'trend_min_di_separation': 5.0,
                'trend_adx_slope_min': 0.0,
                'trend_trailing_atr_mult': 2.0,
                'trend_tp_r_multiples': [[1.0, 0.5], [3.0, 0.5]],
                'trend_max_hold_bars': 96,
                # Range regime - Donchian Fast (best)
                'range_type': 'donchian',
                'range_dc_period': 10,
                'range_rsi_period': 14,
                'range_rsi_oversold': 35.0,
                'range_rsi_overbought': 65.0,
                'range_adx_max': 25.0,
                'range_tp_r_multiples': [[1.0, 1.0]],
                'range_sl_atr': 1.0,
                'range_max_hold': 8
            }
        },
        'risk': {
            'max_daily_loss_pct': 0.03,
            'max_drawdown_pct': 0.10,
            'max_positions': 3,
            'risk_per_trade_pct': 0.01
        },
        'emotional_index': {
            'period': 7,
            'extreme_fear_threshold': 25,
            'extreme_greed_threshold': 75
        },
        'volume_profile': {
            'vah_val_touch_threshold_pct': 0.3,
            'session_bars': 100
        },
        'symbols': {
            'XAUUSD.s': {
                'tick_size': 0.01,
                'contract_size': 100,
                'volume_min': 0.01,
                'volume_max': 100,
                'volume_step': 0.01
            }
        },
        'backtest': {
            'initial_equity': 50000,
            'commission_per_lot': 5.0,
            'slippage_ticks': 1,
            'timeframe': 'M15'
        }
    }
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
        return result, runner
    finally:
        Path(config_path).unlink()


def main():
    df = load_data('M15')
    print(f"M15 Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")

    config = create_final_config()
    result, runner = run_backtest(config, df)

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

    print("\n=== FINAL BACKTEST RESULTS (Phase 8h Trend + DC_Fast Range) ===")
    print(f"Total Trades: {result['total_trades']} (Range: {range_trades}, Trend: {trend_trades})")
    print(f"Win Rate: {result['win_rate']*100:.1f}%")
    print(f"Profit Factor: {pf:.2f}")
    print(f"Total PnL: ${result['total_pnl']:.2f}")
    print(f"Max Drawdown: {result['max_drawdown']*100:.2f}%")
    print(f"Expectancy: ${expectancy:.2f}/trade")
    print(f"Final Equity: ${result['final_equity']:,.2f}")

    if len(trades_df) > 0:
        print(f"\nTrades by Regime:")
        print(trades_df['regime'].value_counts())
        print(f"\nPnL by Regime:")
        print(trades_df.groupby('regime')['pnl'].agg(['sum', 'mean', 'count']))
        print(f"\nWin Rate by Regime:")
        for regime in trades_df['regime'].unique():
            rtrades = trades_df[trades_df['regime'] == regime]
            wr = len(rtrades[rtrades['pnl'] > 0]) / len(rtrades) * 100
            print(f"  {regime}: {wr:.1f}% ({len(rtrades)} trades)")

        print("\nExit Reasons:")
        print(trades_df['reason'].value_counts())

        # Save trades
        trades_df.to_csv('trades_final_config.csv', index=False)
        print("\nTrades saved to trades_final_config.csv")

    # Compare with trend-only
    print("\n=== COMPARISON ===")
    print(f"Phase 8h Trend Only:  170 trades, 80.6% WR, PF 2.16, $996 PnL, 0.20% DD")
    print(f"Final (Trend+Range):  {result['total_trades']} trades, {result['win_rate']*100:.1f}% WR, PF {pf:.2f}, ${result['total_pnl']:.0f} PnL, {result['max_drawdown']*100:.2f}% DD")
    print(f"Improvement: +{result['total_trades']-170} trades (+{(result['total_trades']-170)/170*100:.1f}%), +${result['total_pnl']-996:.0f} PnL (+{(result['total_pnl']-996)/996*100:.1f}%)")


if __name__ == "__main__":
    main()