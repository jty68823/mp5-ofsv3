#!/usr/bin/env python3
"""
Final Production Backtest - Using trading_rules_optimized.yaml with DC_Fast range enabled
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
    df = load_data('M15')
    print(f"M15 Data: {len(df)} bars, {df.index[0]} to {df.index[-1]}")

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

    print("\n=== PRODUCTION BACKTEST RESULTS (trading_rules_optimized.yaml + DC_Fast Range) ===")
    print(f"Lot sizing: base_lot_per_ref=0.01 per $50k (0.05 for 1000x leverage)")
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
        trades_df.to_csv('trades_production_config.csv', index=False)
        print("\nTrades saved to trades_production_config.csv")

    # Compare with trend-only
    print("\n=== COMPARISON (base_lot_per_ref=0.01) ===")
    print(f"Phase 8h Trend Only:  170 trades, 80.6% WR, PF 2.16, $996 PnL, 0.20% DD")
    print(f"Final (Trend+Range):  {result['total_trades']} trades, {result['win_rate']*100:.1f}% WR, PF {pf:.2f}, ${result['total_pnl']:.0f} PnL, {result['max_drawdown']*100:.2f}% DD")
    print(f"Improvement: +{result['total_trades']-170} trades (+{(result['total_trades']-170)/170*100:.1f}%), +${result['total_pnl']-996:.0f} PnL (+{(result['total_pnl']-996)/996*100:.1f}%)")

    # Production config (0.05 lot)
    print("\n=== PRODUCTION PROJECTION (0.05 lot, MT5 1000x) ===")
    pnl_005 = result['total_pnl'] * 5  # 0.05 / 0.01 = 5x
    dd_005 = result['max_drawdown'] * 100 * 5  # scales linearly
    print(f"Projected PnL: ${pnl_005:.0f}")
    print(f"Projected Max DD: {dd_005:.2f}%")
    print(f"Return/DD Ratio: {pnl_005/50000/100 / (dd_005/100):.2f}")


if __name__ == "__main__":
    main()