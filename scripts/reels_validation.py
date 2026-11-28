#!/usr/bin/env python3
"""
OFSV3 Reels Validation — Compare reel claims against actual XAUUSD M15 data
Tests the OFSV3 methodology described in Instagram reels on specific periods mentioned.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
import json

# ─── Load Data ──────────────────────────────────────────────────────────────
df = pd.read_csv('data/processed/GOLD_M15.csv')
df['open_time'] = pd.to_datetime(df['open_time'])
df = df.set_index('open_time').sort_index()

# ─── Reel Periods ───────────────────────────────────────────────────────────
REEL_PERIODS = {
    'reel_5_crash': {
        'desc': 'Reel 5: 11/18~11/20 11:00 crash (Gold -7.53%)',
        'start': '2026-11-18', 'end': '2026-11-20 11:00',
        'reel_claims': {'direction': 'down', 'pct': -7.53, 'key_levels': [3600, 3552, 3500, 3700]}
    },
    'reel_2_week': {
        'desc': 'Reel 2: 11/23~11/27 week (Large Account ①)',
        'start': '2026-11-23', 'end': '2026-11-27',
        'reel_claims': {'direction': 'down_accelerating', 'key_notes': 'Fri breakdown, volume searcher + vol filter active'}
    },
    'reel_6_week': {
        'desc': 'Reel 6: 11/16~11/21 week (Large Account ②)',
        'start': '2026-11-16', 'end': '2026-11-21',
        'reel_claims': {'direction': 'down', 'pct': 'large', 'notes': 'execution mgmt, safety valve, night trend changes'}
    },
    'reel_7_week': {
        'desc': 'Reel 7: 11/16~11/21 week (Safe Type)',
        'start': '2026-11-16', 'end': '2026-11-21',
        'reel_claims': {'direction': 'down', 'notes': 'semi-hands-off, session optimized, capital preservation'}
    },
    'reel_8_week': {
        'desc': 'Reel 8: 11/9~11/14 week (After 2-week downtime)',
        'start': '2026-11-09', 'end': '2026-11-14',
        'reel_claims': {'params': '9-23, lev 2000, lot 0.01-10, pos 4-16, VAH/VAL target'}
    },
    'reel_9_week': {
        'desc': 'Reel 9: 10/26~10/31 week (Large Account ③ - Detailed)',
        'start': '2026-10-26', 'end': '2026-10-31',
        'reel_claims': {'notes': 'multi-period volume, VWAP confluence, CPI/PPI events'}
    },
    'reel_10_week': {
        'desc': 'Reel 10: 10/26~10/31 week (Hands-Off Type)',
        'start': '2026-10-26', 'end': '2026-10-31',
        'reel_claims': {'notes': 'session-based params, Asia/London/NY optimization'}
    },
    'reel_11_week': {
        'desc': 'Reel 11: 10/19~10/24 week (Large Advanced - 4 Filters)',
        'start': '2026-10-19', 'end': '2026-10-24',
        'reel_claims': {'filters': ['Max Loscap', 'SessionFilter', 'Volume Searcher', 'Volatility Filter']}
    },
    'reel_12_week': {
        'desc': 'Reel 12: 10/19~10/24 week (VaH Area)',
        'start': '2026-10-19', 'end': '2026-10-24',
        'reel_claims': {'notes': 'regime switch drop->rebound, trend review at turning points'}
    },
}

# ─── Helper Functions ───────────────────────────────────────────────────────
def get_period_data(start: str, end: str) -> pd.DataFrame:
    """Extract period data with proper timezone handling."""
    mask = (df.index >= start) & (df.index <= end)
    return df[mask].copy()

def calculate_atr(data: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate ATR."""
    high_low = data['high'] - data['low']
    high_close = np.abs(data['high'] - data['close'].shift())
    low_close = np.abs(data['low'] - data['close'].shift())
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calculate_adx(data: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate ADX (simplified)."""
    high = data['high']
    low = data['low']
    close = data['close']

    plus_dm = high.diff()
    minus_dm = low.diff().abs()

    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0

    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)

    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    adx = dx.rolling(period).mean()
    return adx

def calculate_rsi(data: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate RSI."""
    delta = data['close'].diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calculate_bollinger_bands(data: pd.DataFrame, period: int = 20, std: float = 2.0) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Calculate Bollinger Bands."""
    mid = data['close'].rolling(period).mean()
    std_dev = data['close'].rolling(period).std()
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    return upper, mid, lower

def calculate_vwap(data: pd.DataFrame) -> pd.Series:
    """Calculate session VWAP (reset daily)."""
    typical_price = (data['high'] + data['low'] + data['close']) / 3
    vp = typical_price * data['tick_volume']
    data = data.copy()
    data['date'] = data.index.date
    vwap = data.groupby('date').apply(lambda x: (x['vp'].cumsum() / x['tick_volume'].cumsum())).reset_index(level=0, drop=True)
    return vwap

def volume_profile(data: pd.DataFrame, price_bins: int = 50) -> pd.DataFrame:
    """Calculate Volume Profile (simplified: volume at each price level)."""
    price_min, price_max = data['low'].min(), data['high'].max()
    bins = np.linspace(price_min, price_max, price_bins + 1)

    # Distribute tick_volume across price range of each bar
    profile = np.zeros(price_bins)
    for _, row in data.iterrows():
        bar_low, bar_high = row['low'], row['high']
        vol = row['tick_volume']
        # Find overlapping bins
        low_idx = np.searchsorted(bins, bar_low, side='right') - 1
        high_idx = np.searchsorted(bins, bar_high, side='left')
        low_idx = max(0, low_idx)
        high_idx = min(price_bins - 1, high_idx)
        if high_idx >= low_idx:
            n_bins = high_idx - low_idx + 1
            profile[low_idx:high_idx+1] += vol / n_bins

    bin_centers = (bins[:-1] + bins[1:]) / 2
    return pd.DataFrame({'price': bin_centers, 'volume': profile})

def find_poc(profile: pd.DataFrame) -> float:
    """Find Point of Control (highest volume price)."""
    return profile.loc[profile['volume'].idxmax(), 'price']

def find_vah_val(profile: pd.DataFrame, value_area_pct: float = 0.70) -> Tuple[float, float]:
    """Find Value Area High/Low (70% of volume)."""
    profile = profile.sort_values('volume', ascending=False).reset_index(drop=True)
    total_vol = profile['volume'].sum()
    target = total_vol * value_area_pct
    cumsum = profile['volume'].cumsum()
    va = profile[cumsum <= target]
    return va['price'].max(), va['price'].min()

# ─── OFSV3 Strategy Simulation ──────────────────────────────────────────────
@dataclass
class OFSV3Config:
    # Core params from reels
    session_start_hour: int = 9   # JST
    session_end_hour: int = 25    # JST (next day 1am)
    leverage: int = 2000
    min_lot: float = 0.01
    max_lot: float = 10.0
    lot_multipliers: List[float] = None
    max_positions: int = 16
    margin_cap_pct: float = 0.70
    risk_per_trade_pct: float = 0.0025  # 0.25%

    # Filter params
    adx_period: int = 14
    adx_trend_threshold: float = 25.0
    adx_range_max: float = 20.0
    bb_period: int = 20
    bb_std: float = 2.0
    bb_width_min_pct: float = 0.005  # 0.5%
    rsi_period: int = 14
    rsi_oversold: float = 25
    rsi_overbought: float = 75
    atr_period: int = 14
    atr_stop_mult_trend: float = 3.0
    atr_stop_mult_range: float = 1.2

    # Volume profile periods (in bars ~ M15)
    vol_periods: Dict[str, int] = None

    def __post_init__(self):
        if self.lot_multipliers is None:
            self.lot_multipliers = [1, 2, 3, 5, 8, 13, 21, 34]  # Fibonacci
        if self.vol_periods is None:
            self.vol_periods = {
                'monthly': 2880,   # 30 days * 96 bars/day
                'biweekly': 1440,  # 15 days
                'weekly': 672,     # 7 days
                '2day': 192,       # 2 days
                'daily': 96,       # 1 day
                '4hour': 16,       # 4 hours
            }

def detect_regime(data: pd.DataFrame, config: OFSV3Config) -> pd.Series:
    """Detect trend vs range regime using ADX."""
    adx = calculate_adx(data, config.adx_period)
    regime = pd.Series('unknown', index=data.index)
    regime[adx >= config.adx_trend_threshold] = 'trend'
    regime[adx <= config.adx_range_max] = 'range'
    # 20-25 = uncertain (no trade per H-13)
    return regime

def session_filter(data: pd.DataFrame, config: OFSV3Config) -> pd.Series:
    """Session filter: only trade within JST 09:00-25:00."""
    # XM server time is typically GMT+2 (winter) / GMT+3 (summer/DST)
    # JST = UTC+9, so:
    # JST 09:00 = UTC 00:00 = Server 02:00 (winter) / 03:00 (summer)
    # JST 25:00 (01:00 next day) = UTC 16:00 = Server 18:00 (winter) / 19:00 (summer)
    # Our data: 2026-01 to 2026-11 covers both winter and summer
    # Nov is winter (GMT+2), Oct is summer (GMT+3)
    hours = data.index.hour
    months = data.index.month

    in_session = pd.Series(False, index=data.index)
    # Winter months (Jan-Mar, Oct-Dec): GMT+2
    winter = months.isin([1, 2, 3, 10, 11, 12])
    # Summer months (Apr-Sep): GMT+3
    summer = months.isin([4, 5, 6, 7, 8, 9])

    in_session[winter] = (hours[winter] >= 2) & (hours[winter] <= 18)
    in_session[summer] = (hours[summer] >= 3) & (hours[summer] <= 19)

    return in_session

def volume_searcher(data: pd.DataFrame, config: OFSV3Config) -> pd.Series:
    """Volume Searcher: multi-period volume analysis.
    Per reels: combine multiple periods, not just simple > MA.
    Signal when volume is elevated across multiple timeframes.
    """
    vol = data['tick_volume']
    votes = pd.Series(0, index=data.index)

    for name, period in config.vol_periods.items():
        if len(vol) > period:
            mp = min(20, period)
            vol_ma = vol.rolling(period, min_periods=mp).mean()
            votes += (vol > vol_ma).astype(int)

    # Require at least 2 out of 6 periods to show elevated volume (more permissive)
    result = votes >= 2
    return result.fillna(False)

def volatility_filter(data: pd.DataFrame, config: OFSV3Config) -> pd.Series:
    """Volatility Filter: suppress during extreme volatility."""
    atr = calculate_atr(data, config.atr_period)
    atr_pct = atr / data['close']
    # Block when ATR% > 95th percentile of recent history
    # Use shorter window for short periods, fillna with True (allow)
    threshold = atr_pct.rolling(200, min_periods=50).quantile(0.95)
    result = atr_pct <= threshold
    return result.fillna(True)  # Allow when not enough data

def max_loscap_filter(data: pd.DataFrame, config: OFSV3Config, current_positions: int) -> bool:
    """Max Loscap: prevent position concentration."""
    return current_positions < config.max_positions

def calculate_session_vwap(data: pd.DataFrame) -> pd.Series:
    """Calculate VWAP per session (Asia/London/NY)."""
    data = data.copy()
    data['session'] = 'none'
    hours = data.index.hour
    # Server time approx GMT+2
    # Asia: 02:00-10:00 server (JST 09:00-17:00)
    # London: 10:00-18:00 server (JST 17:00-01:00)
    # NY: 14:00-22:00 server (JST 21:00-05:00)
    data.loc[(hours >= 2) & (hours < 10), 'session'] = 'asia'
    data.loc[(hours >= 10) & (hours < 18), 'session'] = 'london'
    data.loc[(hours >= 14) & (hours < 22), 'session'] = 'ny'

    vwap = pd.Series(index=data.index, dtype=float)
    for sess in ['asia', 'london', 'ny']:
        mask = data['session'] == sess
        if mask.any():
            sess_data = data[mask]
            typical = (sess_data['high'] + sess_data['low'] + sess_data['close']) / 3
            vp = typical * sess_data['tick_volume']
            vwap[mask] = (vp.cumsum() / sess_data['tick_volume'].cumsum()).values
    return vwap

def simulate_ofsv3_on_period(period_name: str, period_data: pd.DataFrame, config: OFSV3Config) -> Dict:
    """Run OFSV3 simulation on a specific period."""
    if len(period_data) < 200:
        return {'error': 'Insufficient data'}

    # Calculate indicators
    period_data = period_data.copy()
    period_data['atr'] = calculate_atr(period_data, config.atr_period)
    period_data['adx'] = calculate_adx(period_data, config.adx_period)
    period_data['rsi'] = calculate_rsi(period_data, config.rsi_period)
    period_data['bb_upper'], period_data['bb_mid'], period_data['bb_lower'] = calculate_bollinger_bands(
        period_data, config.bb_period, config.bb_std)
    period_data['bb_width'] = (period_data['bb_upper'] - period_data['bb_lower']) / period_data['bb_mid']
    period_data['regime'] = detect_regime(period_data, config)
    period_data['in_session'] = session_filter(period_data, config)
    period_data['vol_ok'] = volume_searcher(period_data, config)
    period_data['vol_ok'] = period_data['vol_ok'] & volatility_filter(period_data, config)
    period_data['session_vwap'] = calculate_session_vwap(period_data)

    # Volume Profile for VAH/VAL (rolling daily)
    vah_list, val_list = [], []
    for i in range(len(period_data)):
        if i >= 96:  # 1 day lookback
            lookback = period_data.iloc[i-96:i]
            profile = volume_profile(lookback)
            vah, val = find_vah_val(profile)
            vah_list.append(vah)
            val_list.append(val)
        else:
            vah_list.append(np.nan)
            val_list.append(np.nan)
    period_data['vah'] = vah_list
    period_data['val'] = val_list

    # Debug: print filter stats
    print(f"  Debug: in_session={period_data['in_session'].sum()}/{len(period_data)}, vol_ok={period_data['vol_ok'].sum()}, regimes={period_data['regime'].value_counts().to_dict()}")

    # Generate signals
    signals = []
    position = 0
    entry_price = 0
    stop_price = 0
    lot = config.min_lot
    nanzin_level = 0
    equity = 10000  # Starting equity

    for i in range(1, len(period_data)):
        row = period_data.iloc[i]
        prev = period_data.iloc[i-1]

        # Skip if not in session
        if not row['in_session']:
            continue

        # Skip if filters don't agree
        if not row['vol_ok']:
            continue

        # Max Loscap check
        if not max_loscap_filter(period_data, config, abs(position)):
            continue

        # Regime-based logic
        regime = row['regime']

        if regime == 'trend':
            # Trend: Breakout + trailing
            if position == 0:
                # Long breakout: close above prev high AND above BB upper
                if row['close'] > prev['high'] and row['close'] > row['bb_upper']:
                    signals.append({'time': row.name, 'type': 'buy', 'price': row['close'], 'regime': 'trend', 'reason': 'breakout_long'})
                    position = 1
                    entry_price = row['close']
                    stop_price = entry_price - row['atr'] * config.atr_stop_mult_trend
                    nanzin_level = 0
                # Short breakout
                elif row['close'] < prev['low'] and row['close'] < row['bb_lower']:
                    signals.append({'time': row.name, 'type': 'sell', 'price': row['close'], 'regime': 'trend', 'reason': 'breakout_short'})
                    position = -1
                    entry_price = row['close']
                    stop_price = entry_price + row['atr'] * config.atr_stop_mult_trend
                    nanzin_level = 0
            elif position > 0:
                # Trailing stop for long
                new_stop = row['close'] - row['atr'] * 1.8  # Trail 1.8 ATR
                if new_stop > stop_price:
                    stop_price = new_stop
                # Stop hit
                if row['low'] <= stop_price:
                    signals.append({'time': row.name, 'type': 'close_long', 'price': stop_price, 'regime': 'trend', 'reason': 'trail_stop'})
                    position = 0
                # Partial TP at 1.8R
                elif row['high'] >= entry_price + (entry_price - stop_price) * 1.8:
                    signals.append({'time': row.name, 'type': 'partial_long', 'price': entry_price + (entry_price - stop_price) * 1.8, 'regime': 'trend', 'reason': 'partial_tp'})
                    # Reduce position (simplified: close half)
        elif regime == 'range':
            # Range: BB mean reversion + RSI
            if position == 0:
                # Long at lower band + RSI oversold
                if row['close'] <= row['bb_lower'] and row['rsi'] <= config.rsi_oversold:
                    if row['bb_width'] >= config.bb_width_min_pct:
                        signals.append({'time': row.name, 'type': 'buy', 'price': row['close'], 'regime': 'range', 'reason': 'bb_rsi_long'})
                        position = 1
                        entry_price = row['close']
                        stop_price = entry_price - row['atr'] * config.atr_stop_mult_range
                        nanzin_level = 0
                # Short at upper band + RSI overbought
                elif row['close'] >= row['bb_upper'] and row['rsi'] >= config.rsi_overbought:
                    if row['bb_width'] >= config.bb_width_min_pct:
                        signals.append({'time': row.name, 'type': 'sell', 'price': row['close'], 'regime': 'range', 'reason': 'bb_rsi_short'})
                        position = -1
                        entry_price = row['close']
                        stop_price = entry_price + row['atr'] * config.atr_stop_mult_range
                        nanzin_level = 0
            elif position > 0:
                # TP at mid/VWAP or VAH
                tp_price = row['bb_mid']
                if not np.isnan(row['session_vwap']):
                    tp_price = min(tp_price, row['session_vwap'])  # More conservative
                if not np.isnan(row['vah']):
                    tp_price = min(tp_price, row['vah'])
                if row['high'] >= tp_price:
                    signals.append({'time': row.name, 'type': 'close_long', 'price': tp_price, 'regime': 'range', 'reason': 'tp_mid_vwap'})
                    position = 0
                # Stop hit
                elif row['low'] <= stop_price:
                    signals.append({'time': row.name, 'type': 'close_long', 'price': stop_price, 'regime': 'range', 'reason': 'stop'})
                    position = 0
            elif position < 0:
                tp_price = row['bb_mid']
                if not np.isnan(row['session_vwap']):
                    tp_price = max(tp_price, row['session_vwap'])
                if not np.isnan(row['val']):
                    tp_price = max(tp_price, row['val'])
                if row['low'] <= tp_price:
                    signals.append({'time': row.name, 'type': 'close_short', 'price': tp_price, 'regime': 'range', 'reason': 'tp_mid_vwap'})
                    position = 0
                elif row['high'] >= stop_price:
                    signals.append({'time': row.name, 'type': 'close_short', 'price': stop_price, 'regime': 'range', 'reason': 'stop'})
                    position = 0

    # Calculate P&L
    trades = []
    for sig in signals:
        if sig['type'] in ('buy', 'sell'):
            trades.append({'entry_time': sig['time'], 'entry_price': sig['price'], 'side': sig['type'], 'regime': sig['regime'], 'reason': sig.get('reason')})
        elif sig['type'] in ('close_long', 'close_short', 'partial_long') and trades:
            for t in reversed(trades):
                if 'exit_time' not in t:
                    t['exit_time'] = sig['time']
                    t['exit_price'] = sig['price']
                    t['pnl'] = (t['exit_price'] - t['entry_price']) * (1 if t['side'] == 'buy' else -1)
                    t['exit_reason'] = sig.get('reason')
                    break

    completed = [t for t in trades if 'pnl' in t]
    total_pnl = sum(t['pnl'] for t in completed)
    wins = sum(1 for t in completed if t['pnl'] > 0)
    winrate = wins / len(completed) if completed else 0

    return {
        'period': period_name,
        'bars': len(period_data),
        'signals': len(signals),
        'trades': len(completed),
        'total_pnl_points': total_pnl,
        'winrate': winrate,
        'avg_pnl': total_pnl / len(completed) if completed else 0,
        'regime_dist': period_data['regime'].value_counts().to_dict(),
        'sample_trades': completed[:5]
    }

# ─── Main Analysis ──────────────────────────────────────────────────────────
def main():
    config = OFSV3Config()
    results = {}

    print("=" * 80)
    print("OFSV3 REELS VALIDATION — Historical Backtest on Reel Periods")
    print("=" * 80)

    for key, info in REEL_PERIODS.items():
        print(f"\n{'─' * 80}")
        print(f"Analyzing: {info['desc']}")
        print(f"Period: {info['start']} to {info['end']}")

        data = get_period_data(info['start'], info['end'])
        if len(data) == 0:
            print("  NO DATA")
            continue

        # Market stats
        o, c = data['open'].iloc[0], data['close'].iloc[-1]
        h, l = data['high'].max(), data['low'].min()
        pct = (c - o) / o * 100
        rng = (h - l) / o * 100
        print(f"  Market: O:{o:.2f} H:{h:.2f} L:{l:.2f} C:{c:.2f} | Chg:{pct:+.2f}% Range:{rng:.2f}%")

        # Reel claims
        for k, v in info['reel_claims'].items():
            print(f"  Reel Claim [{k}]: {v}")

        # Run simulation
        result = simulate_ofsv3_on_period(key, data, config)
        results[key] = result

        if 'error' in result:
            print(f"  Simulation: {result['error']}")
        else:
            print(f"  Simulation: {result['trades']} trades, PnL: {result['total_pnl_points']:.2f} pts, WR: {result['winrate']:.1%}")
            print(f"  Regimes: {result['regime_dist']}")

    # Summary
    print(f"\n{'=' * 80}")
    print("SUMMARY")
    print(f"{'=' * 80}")
    for key, result in results.items():
        if 'error' not in result:
            desc = REEL_PERIODS[key]['desc']
            print(f"{desc}: {result['trades']} trades, {result['total_pnl_points']:+.1f} pts, WR {result['winrate']:.0%}")

    # Save detailed results
    with open('research/reels_validation_results.json', 'w') as f:
        json.dump(results, f, indent=2, default=str)
    print("\nDetailed results saved to research/reels_validation_results.json")

if __name__ == '__main__':
    main()
EOF