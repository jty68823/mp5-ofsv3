#!/usr/bin/env python3
"""
MT5 1000x Leverage Test for OFSV3
Tests different leverage/position sizing configurations
"""

import yaml
import pandas as pd
import numpy as np
import sys
sys.path.append('.')

from ofsv3_bot_v2 import OFSV3Engine, BacktestRunner, MarketData, RegimeType


def run_leverage_test(
    df: pd.DataFrame,
    params_path: str,
    leverage: int = 1000,
    base_lot_per_50k: float = 0.01,
    risk_pct_per_trade: float = 0.02,
    symbol: str = "XAUUSD.s"
) -> dict:
    """Run backtest with specific leverage settings"""

    # Load params and modify for leverage
    with open(params_path, 'r', encoding='utf-8') as f:
        params = yaml.safe_load(f)

    # Contract size for XAUUSD.s = 100 (1 lot = 100 oz)
    # At 1000x leverage, margin for 1 lot = (price * 100) / 1000
    # e.g., at $2000 gold: margin = $200 per lot
    # $50,000 equity -> can hold ~250 lots at 1000x (but we use much less)

    # Adjust lot sizing based on leverage
    # base_lot_per_ref: lots per $50,000 reference balance
    # At 1000x, we can be more aggressive
    params['lot_sizing']['base_lot_per_ref'] = base_lot_per_50k
    params['lot_sizing']['initial_lot'] = base_lot_per_50k

    # Risk-based position sizing: risk X% of equity per trade
    # SL distance in ATR -> convert to price -> lots = risk_amount / (SL_price_dist * contract_size)
    params['risk']['max_position_pct_equity'] = risk_pct_per_trade * 10  # Allow up to 10x risk for max position

    # Save temp params
    temp_path = f"temp_leverage_{leverage}x_{base_lot_per_50k}lot.yaml"
    with open(temp_path, 'w', encoding='utf-8') as f:
        yaml.dump(params, f)

    runner = BacktestRunner(temp_path, symbol)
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

        # Max leverage used
        max_lots = trades['size'].max() if 'size' in trades.columns else 0
        avg_lots = trades['size'].mean() if 'size' in trades.columns else 0
    else:
        pf = 0
        avg_win = 0
        avg_loss = 0
        expectancy = 0
        max_lots = 0
        avg_lots = 0

    import os
    os.remove(temp_path)

    return {
        'leverage': leverage,
        'base_lot_per_50k': base_lot_per_50k,
        'risk_pct': risk_pct_per_trade,
        'total_trades': total_trades,
        'win_rate': win_rate,
        'total_pnl': total_pnl,
        'profit_factor': pf,
        'max_dd_pct': max_dd * 100,
        'final_equity': final_equity,
        'avg_win': avg_win,
        'avg_loss': avg_loss,
        'expectancy': expectancy,
        'max_lots': max_lots,
        'avg_lots': avg_lots,
        'return_pct': (final_equity - 50000) / 50000 * 100
    }


def test_leverage_configs():
    """Test various leverage configurations"""

    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    params_path = "trading_rules_optimized.yaml"

    configs = [
        # (leverage, base_lot_per_50k, risk_pct, label)
        (100, 0.01, 0.01, "Conservative (100x, 1% risk)"),
        (100, 0.02, 0.02, "Conservative+ (100x, 2% risk)"),
        (200, 0.01, 0.01, "Moderate (200x, 1% risk)"),
        (200, 0.02, 0.02, "Moderate+ (200x, 2% risk)"),
        (500, 0.01, 0.01, "Aggressive (500x, 1% risk)"),
        (500, 0.02, 0.02, "Aggressive+ (500x, 2% risk)"),
        (1000, 0.01, 0.01, "MT5 Max (1000x, 1% risk)"),
        (1000, 0.02, 0.02, "MT5 Max+ (1000x, 2% risk)"),
        (1000, 0.05, 0.02, "MT5 High Size (1000x, 2% risk, 0.05 base)"),
        (1000, 0.10, 0.02, "MT5 Very High (1000x, 2% risk, 0.10 base)"),
    ]

    results = []

    for leverage, base_lot, risk_pct, label in configs:
        print(f"\n=== Testing: {label} ===")
        try:
            result = run_leverage_test(df, params_path, leverage, base_lot, risk_pct)
            results.append({**result, 'label': label})
            print(f"  Trades: {result['total_trades']}, WR: {result['win_rate']*100:.1f}%, PF: {result['profit_factor']:.2f}")
            print(f"  PnL: ${result['total_pnl']:.2f}, MaxDD: {result['max_dd_pct']:.2f}%, Return: {result['return_pct']:.2f}%")
            print(f"  Avg lots: {result['avg_lots']:.4f}, Max lots: {result['max_lots']:.4f}")
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({'label': label, 'error': str(e)})

    return pd.DataFrame(results)


if __name__ == "__main__":
    print("MT5 1000x Leverage Configuration Test")
    print("="*60)

    results_df = test_leverage_configs()

    # Summary
    print("\n" + "="*100)
    print("LEVERAGE TEST RESULTS SUMMARY")
    print("="*100)
    print(f"{'Config':<30} {'Trades':>6} {'WR%':>6} {'PF':>6} {'PnL':>10} {'MaxDD%':>7} {'Return%':>8} {'AvgLot':>8} {'MaxLot':>8}")
    print("-"*100)

    for _, r in results_df.iterrows():
        if 'error' not in r:
            print(f"{r['label']:<30} {r['total_trades']:>6} {r['win_rate']*100:>5.1f} {r['profit_factor']:>6.2f} {r['total_pnl']:>10.2f} {r['max_dd_pct']:>6.2f} {r['return_pct']:>7.2f} {r['avg_lots']:>8.4f} {r['max_lots']:>8.4f}")
        else:
            print(f"{r['label']:<30} ERROR: {r['error']}")

    # Save
    results_df.to_csv('leverage_test_results.csv', index=False)
    print("\nResults saved to leverage_test_results.csv")

    # Find best config by return/dd ratio
    valid = results_df[~results_df['total_pnl'].isna()] if 'total_pnl' in results_df.columns else results_df
    if len(valid) > 0:
        valid = valid.copy()
        valid['return_dd_ratio'] = valid['return_pct'] / valid['max_dd_pct'].replace(0, 0.01)
        best = valid.loc[valid['return_dd_ratio'].idxmax()]
        print(f"\n>>> Best Risk-Adjusted Return: {best['label']} (Return/DD = {best['return_dd_ratio']:.2f})")