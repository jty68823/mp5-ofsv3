#!/usr/bin/env python3
"""
M1 Timeframe Test - Using production config
"""
import pandas as pd
import numpy as np
import yaml
import sys
from pathlib import Path
sys.path.insert(0, '.')

from ofsv3_bot_v2 import BacktestRunner


def load_data(timeframe='M1'):
    """Load and resample data to M1"""
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    # M1 requires tick data or we simulate from M15
    # Since we only have M15, we'll upsample with interpolation (not ideal but for testing)
    rule = '1min'
    df = df.resample(rule).agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum'
    }).dropna()

    # Interpolate OHLC for missing minutes
    df = df.interpolate(method='time')

    return df


def create_production_config():
    """Create production config based on trading_rules_optimized.yaml + DC_Fast range"""
    with open('trading_rules_optimized.yaml', 'r') as f:
        config = yaml.safe_load(f)

    # Add DC_Fast range regime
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
        return result, runner
    finally:
        Path(config_path).unlink()


def main():
    df = load_data('M1')
    print(f"M1 Data (upsampled from M15): {len(df)} bars, {df.index[0]} to {df.index[-1]}")

    config = create_production_config()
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

    print("\n=== M1 BACKTEST RESULTS (Production Config) ===")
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
        trades_df.to_csv('trades_M1.csv', index=False)
        print("\nTrades saved to trades_M1.csv")


if __name__ == "__main__":
    main()