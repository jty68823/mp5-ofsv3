"""
OFSV3 MT5 Integration Module
Python interface for MetaTrader 5 - Live/Paper Trading with Phase 8h Parameters
"""
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import logging
import json
import time
from pathlib import Path

# Phase 8h Optimized Parameters (Trend + Range DC_Fast)
PHASE_8H_PARAMS = {
    # Regime Detection
    "adx_period": 14,
    "adx_threshold": 30.0,
    "adx_persistence": 25.0,
    "atr_min": 5.0,
    "atr_max": 25.0,

    # Trend Regime (ADX >= 30, ATR 5-25)
    "trend_lookback": 100,
    "trend_atr_stop_mult": 1.5,
    "trend_trailing_mult": 2.0,
    "trend_tp1_r_mult": 1.0,
    "trend_tp1_ratio": 0.5,
    "trend_tp2_r_mult": 3.0,
    "trend_tp2_ratio": 0.5,
    "trend_max_hold_bars": 96,

    # Range Regime - Donchian Channel Fast (DC_Fast) - ENABLED
    "range_enabled": True,
    "range_type": "donchian",           # "donchian" or "keltner" or "bb"
    "range_dc_period": 10,
    "range_rsi_period": 14,
    "range_rsi_oversold": 35.0,
    "range_rsi_overbought": 65.0,
    "range_adx_max": 25.0,
    "range_atr_stop_mult": 1.0,
    "range_tp_r_mult": 1.0,
    "range_tp_ratio": 1.0,
    "range_max_hold_bars": 8,

    # Risk & Sizing
    "risk_pct": 0.25,
    "max_positions": 3,
    "max_daily_loss_pct": 1.0,
    "max_equity_dd_pct": 5.0,
    "compounding": True,

    # Cost Model
    "slippage_points": 1.0,
    "commission_per_lot": 5.0,

    # Symbol
    "symbol": "GOLD",
    "timeframe": mt5.TIMEFRAME_M15,
    "magic": 987654321,
}

@dataclass
class Position:
    """Position tracking for paper/live trading"""
    ticket: int
    symbol: str
    direction: int  # 1=BUY, -1=SELL
    volume: float
    entry_price: float
    stop_loss: float
    tp1_price: float
    tp2_price: float
    entry_time: datetime
    entry_bar_index: int
    highest_price: float
    lowest_price: float
    tp1_taken: bool = False
    tp2_taken: bool = False
    realized_pnl: float = 0.0
    swap_accum: float = 0.0
    commission_paid: float = 0.0
    regime: str = "TREND"
    tag: str = ""

@dataclass
class AccountState:
    """Account state tracking"""
    balance: float = 0.0
    equity: float = 0.0
    margin: float = 0.0
    free_margin: float = 0.0
    daily_pnl: float = 0.0
    peak_equity: float = 0.0
    day_blocked: bool = False
    mdd_halted: bool = False
    last_day: int = 0

class MT5Connector:
    """MetaTrader 5 connection manager"""

    def __init__(self, login: int = None, password: str = None, server: str = None, path: str = None):
        self.login = login
        self.password = password
        self.server = server
        self.path = path
        self.connected = False
        self.logger = logging.getLogger("MT5Connector")

    def connect(self) -> bool:
        """Initialize MT5 connection"""
        if self.path:
            if not mt5.initialize(self.path):
                self.logger.error(f"MT5 initialize failed: {mt5.last_error()}")
                return False
        else:
            if not mt5.initialize():
                self.logger.error(f"MT5 initialize failed: {mt5.last_error()}")
                return False

        if self.login and self.password and self.server:
            authorized = mt5.login(self.login, password=self.password, server=self.server)
            if not authorized:
                self.logger.error(f"MT5 login failed: {mt5.last_error()}")
                return False

        self.connected = True
        self.logger.info("MT5 connected successfully")
        return True

    def disconnect(self):
        """Shutdown MT5 connection"""
        mt5.shutdown()
        self.connected = False
        self.logger.info("MT5 disconnected")

    def get_symbol_info(self, symbol: str) -> Dict:
        """Get symbol specifications"""
        info = mt5.symbol_info(symbol)
        if info is None:
            return {}
        return {
            "tick_size": info.trade_tick_size,
            "tick_value": info.trade_tick_value,
            "volume_step": info.volume_step,
            "volume_min": info.volume_min,
            "volume_max": info.volume_max,
            "contract_size": info.trade_contract_size,
            "spread": info.spread,
            "digits": info.digits,
        }

    def get_rates(self, symbol: str, timeframe: int, count: int) -> pd.DataFrame:
        """Get historical rates"""
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is None:
            return pd.DataFrame()

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        df.columns = ['open', 'high', 'low', 'close', 'tick_volume', 'spread', 'real_volume']
        return df

    def get_tick(self, symbol: str) -> Dict:
        """Get current tick"""
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return {}
        return {
            "bid": tick.bid,
            "ask": tick.ask,
            "last": tick.last,
            "time": datetime.fromtimestamp(tick.time),
            "flags": tick.flags,
        }

    def get_account_info(self) -> Dict:
        """Get account info"""
        info = mt5.account_info()
        if info is None:
            return {}
        return {
            "balance": info.balance,
            "equity": info.equity,
            "margin": info.margin,
            "free_margin": info.margin_free,
            "leverage": info.leverage,
            "currency": info.currency,
        }

    def get_positions(self, symbol: str = None) -> List[Dict]:
        """Get open positions"""
        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()

        if positions is None:
            return []

        result = []
        for pos in positions:
            result.append({
                "ticket": pos.ticket,
                "symbol": pos.symbol,
                "type": pos.type,  # 0=BUY, 1=SELL
                "volume": pos.volume,
                "price_open": pos.price_open,
                "sl": pos.sl,
                "tp": pos.tp,
                "price_current": pos.price_current,
                "profit": pos.profit,
                "swap": pos.swap,
                "comment": pos.comment,
                "magic": pos.magic,
            })
        return result

    def send_order(self, request: Dict) -> Dict:
        """Send trading order"""
        result = mt5.order_send(request)
        if result is None:
            return {"success": False, "error": mt5.last_error()}
        return {
            "success": result.retcode == mt5.TRADE_RETCODE_DONE,
            "retcode": result.retcode,
            "order": result.order,
            "deal": result.deal,
            "volume": result.volume,
            "price": result.price,
            "comment": result.comment,
        }

class IndicatorCalculator:
    """Technical indicator calculations matching Phase 8h"""

    def __init__(self, mt5_connector: MT5Connector, symbol: str, timeframe: int):
        self.mt5 = mt5_connector
        self.symbol = symbol
        self.timeframe = timeframe
        self.params = PHASE_8H_PARAMS

    def get_indicators(self, count: int = 200) -> Dict[str, np.ndarray]:
        """Calculate all required indicators"""
        df = self.mt5.get_rates(self.symbol, self.timeframe, count)
        if df.empty:
            return {}

        close = df['close'].values
        high = df['high'].values
        low = df['low'].values
        volume = df['tick_volume'].values

        # ADX
        adx = self._calc_adx(high, low, close, self.params["adx_period"])

        # ATR
        atr = self._calc_atr(high, low, close, 14)

        # Donchian Channel (for range regime)
        dc_period = self.params.get("range_dc_period", 10)
        dc_upper, dc_middle, dc_lower = self._calc_donchian(high, low, dc_period)

        # RSI
        rsi = self._calc_rsi(close, self.params["range_rsi_period"])

        # EMA
        ema_fast = self._calc_ema(close, 20)
        ema_slow = self._calc_ema(close, 50)

        return {
            "adx": adx,
            "atr": atr,
            "dc_upper": dc_upper,
            "dc_middle": dc_middle,
            "dc_lower": dc_lower,
            "rsi": rsi,
            "ema_fast": ema_fast,
            "ema_slow": ema_slow,
            "close": close,
            "high": high,
            "low": low,
            "volume": volume,
        }

    def _calc_adx(self, high, low, close, period: int) -> np.ndarray:
        """Calculate ADX"""
        n = len(close)
        adx = np.full(n, np.nan)

        if n < period * 2:
            return adx

        # True Range
        tr = np.zeros(n)
        tr[0] = high[0] - low[0]
        for i in range(1, n):
            tr[i] = max(
                high[i] - low[i],
                abs(high[i] - close[i-1]),
                abs(low[i] - close[i-1])
            )

        # +DM, -DM
        plus_dm = np.zeros(n)
        minus_dm = np.zeros(n)
        for i in range(1, n):
            up_move = high[i] - high[i-1]
            down_move = low[i-1] - low[i]
            if up_move > down_move and up_move > 0:
                plus_dm[i] = up_move
            if down_move > up_move and down_move > 0:
                minus_dm[i] = down_move

        # Smoothed
        atr_smooth = self._rma(tr, period)
        plus_di = 100 * self._rma(plus_dm, period) / atr_smooth
        minus_di = 100 * self._rma(minus_dm, period) / atr_smooth

        dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
        adx = self._rma(dx, period)

        return adx

    def _rma(self, series: np.ndarray, period: int) -> np.ndarray:
        """Rolling Moving Average (Wilder's)"""
        result = np.full_like(series, np.nan)
        alpha = 1.0 / period
        for i in range(len(series)):
            if i == 0:
                result[i] = series[i]
            elif i < period:
                result[i] = np.nanmean(series[:i+1])
            else:
                result[i] = alpha * series[i] + (1 - alpha) * result[i-1]
        return result

    def _calc_atr(self, high, low, close, period: int) -> np.ndarray:
        """Calculate ATR"""
        n = len(close)
        tr = np.zeros(n)
        tr[0] = high[0] - low[0]
        for i in range(1, n):
            tr[i] = max(
                high[i] - low[i],
                abs(high[i] - close[i-1]),
                abs(low[i] - close[i-1])
            )
        return self._rma(tr, period)

    def _calc_bollinger(self, close, period: int, mult: float):
        """Calculate Bollinger Bands"""
        sma = pd.Series(close).rolling(period).mean().values
        std = pd.Series(close).rolling(period).std().values
        upper = sma + mult * std
        lower = sma - mult * std
        return upper, sma, lower

    def _calc_rsi(self, close, period: int) -> np.ndarray:
        """Calculate RSI"""
        delta = pd.Series(close).diff()
        gain = delta.where(delta > 0, 0).rolling(period).mean()
        loss = -delta.where(delta < 0, 0).rolling(period).mean()
        rs = gain / (loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))
        return rsi.values

    def _calc_ema(self, close, period: int) -> np.ndarray:
        """Calculate EMA"""
        return pd.Series(close).ewm(span=period, adjust=False).mean().values

    def _calc_donchian(self, high, low, period: int):
        """Calculate Donchian Channel"""
        upper = pd.Series(high).rolling(period).max().values
        lower = pd.Series(low).rolling(period).min().values
        middle = (upper + lower) / 2
        return upper, middle, lower

    def check_regime(self, indicators: Dict, bar_idx: int = -1) -> Dict:
        """Check regime and generate signals (Phase 8h logic with DC_Fast range)"""
        i = bar_idx
        adx = indicators["adx"][i]
        atr = indicators["atr"][i]
        close = indicators["close"][i]

        if np.isnan(adx) or np.isnan(atr) or adx <= 0 or atr <= 0:
            return {"regime": "UNKNOWN", "signal": 0}

        # ATR filter
        if atr < self.params["atr_min"] or atr > self.params["atr_max"]:
            return {"regime": "FILTERED_ATR", "signal": 0}

        # ADX persistence (check previous bar)
        if i > 0:
            adx_prev = indicators["adx"][i-1]
            if np.isnan(adx_prev) or adx_prev < self.params["adx_persistence"]:
                return {"regime": "FILTERED_PERSISTENCE", "signal": 0}

        # Regime classification
        is_trend = adx >= self.params["adx_threshold"]
        is_range = adx < self.params["range_adx_max"]

        if is_trend:
            # Trend regime: Breakout
            lookback = self.params["trend_lookback"]
            if i >= lookback:
                high_slice = indicators["high"][i-lookback:i]
                low_slice = indicators["low"][i-lookback:i]
                brk_hi = np.max(high_slice)
                brk_lo = np.min(low_slice)

                if close > brk_hi:
                    return {"regime": "TREND", "signal": 1, "entry_price": close, "atr": atr}
                elif close < brk_lo:
                    return {"regime": "TREND", "signal": -1, "entry_price": close, "atr": atr}

        elif is_range and self.params["range_enabled"]:
            # Range regime: Donchian Channel + RSI (DC_Fast)
            rsi = indicators["rsi"][i]

            # Calculate Donchian on the fly (or cache it)
            if "dc_upper" not in indicators:
                dc_period = self.params.get("range_dc_period", 10)
                dc_upper, dc_middle, dc_lower = self._calc_donchian(
                    indicators["high"], indicators["low"], dc_period
                )
                indicators["dc_upper"] = dc_upper
                indicators["dc_middle"] = dc_middle
                indicators["dc_lower"] = dc_lower

            dc_upper = indicators["dc_upper"][i]
            dc_lower = indicators["dc_lower"][i]

            if np.isnan(dc_upper) or np.isnan(dc_lower) or np.isnan(rsi):
                return {"regime": "RANGE", "signal": 0}

            # Donchian breakout with RSI filter
            if close >= dc_upper and rsi >= self.params["range_rsi_overbought"]:
                # Short at upper channel (mean reversion)
                return {"regime": "RANGE", "signal": -1, "entry_price": close, "atr": atr}
            elif close <= dc_lower and rsi <= self.params["range_rsi_oversold"]:
                # Long at lower channel (mean reversion)
                return {"regime": "RANGE", "signal": 1, "entry_price": close, "atr": atr}

        return {"regime": "TREND" if is_trend else "RANGE", "signal": 0}

class PaperTradingEngine:
    """Paper trading engine with Phase 8h logic"""

    def __init__(self, mt5_connector: MT5Connector, params: Dict = None):
        self.mt5 = mt5_connector
        self.params = params or PHASE_8H_PARAMS
        self.indicator_calc = IndicatorCalculator(mt5_connector, self.params["symbol"], self.params["timeframe"])
        self.positions: List[Position] = []
        self.account = AccountState()
        self.next_ticket = 1000000
        self.bars_processed = 0
        self.last_bar_time = 0
        self.logger = logging.getLogger("PaperTradingEngine")
        self.trade_log = []

        # Initialize account
        acc_info = mt5_connector.get_account_info()
        if acc_info:
            self.account.balance = acc_info["balance"]
            self.account.equity = acc_info["equity"]
            self.account.margin = acc_info["margin"]
            self.account.free_margin = acc_info["free_margin"]
            self.account.peak_equity = acc_info["equity"]

    def run_once(self) -> Dict:
        """Run one iteration (check new bar, manage positions, check entries)"""
        # Get current bar time
        tick = self.mt5.get_tick(self.params["symbol"])
        if not tick:
            return {"status": "no_tick"}

        cur_bar_time = int(tick["time"].timestamp() // 900) * 900  # M15 = 900 sec
        if cur_bar_time == self.last_bar_time:
            return {"status": "same_bar"}

        # Day change check
        self._check_day_change(tick["time"])

        # Update indicators
        indicators = self.indicator_calc.get_indicators(200)
        if not indicators:
            return {"status": "no_indicators"}

        # Manage existing positions
        self._manage_positions(indicators, tick)

        # Check new entries (if not blocked)
        if not self.account.mdd_halted and not self.account.day_blocked:
            self._check_entries(indicators, tick)

        # Log account snapshot periodically
        if self.bars_processed % 96 == 0:  # Daily (96 M15 bars)
            self._log_account_snapshot()

        self.last_bar_time = cur_bar_time
        self.bars_processed += 1

        return {
            "status": "ok",
            "bars_processed": self.bars_processed,
            "open_positions": len(self.positions),
            "equity": self.account.equity,
            "daily_pnl": self.account.daily_pnl,
        }

    def _check_day_change(self, cur_time: datetime):
        """Check for day change and apply swap"""
        cur_day = cur_time.timetuple().tm_yday
        if self.account.last_day != 0 and cur_day != self.account.last_day:
            # Daily reset
            self.account.daily_pnl = 0.0
            self.account.day_blocked = False
            acc_info = self.mt5.get_account_info()
            if acc_info:
                self.account.day_start_equity = acc_info["equity"]

            # Wednesday triple swap
            if cur_time.weekday() == self.params.get("swap_triple_weekday", 2):
                self._apply_triple_swap()

            self.logger.info(f"New trading day: {cur_time.date()}, equity={self.account.day_start_equity:.2f}")

        self.account.last_day = cur_day

    def _apply_triple_swap(self):
        """Apply triple swap for Wednesday"""
        for pos in self.positions:
            swap_per_lot = self._get_swap_per_lot(pos.direction)
            swap = swap_per_lot * pos.volume * 3
            pos.swap_accum += swap
        self.logger.info(f"Triple swap applied to {len(self.positions)} positions")

    def _get_swap_per_lot(self, direction: int) -> float:
        """Get swap per lot (simplified)"""
        # In real implementation, query MT5 for SYMBOL_SWAP_LONG/SHORT
        return -0.5 if direction > 0 else -0.3  # Placeholder

    def _manage_positions(self, indicators: Dict, tick: Dict):
        """Manage open positions: SL, TP1, TP2, Trailing, Max Hold"""
        bid = tick["bid"]
        ask = tick["ask"]
        atr = indicators["atr"][-1]  # Current ATR

        i = len(self.positions) - 1
        while i >= 0:
            pos = self.positions[i]
            cur_price = bid if pos.direction > 0 else ask

            # Update highest/lowest
            if pos.direction > 0:
                pos.highest_price = max(pos.highest_price, cur_price)
            else:
                pos.lowest_price = min(pos.lowest_price, cur_price)

            # Check SL (with gap handling)
            if pos.direction > 0:
                low = indicators["low"][-1]
                if low <= pos.stop_loss:
                    fill_price = min(indicators["open"][-1], pos.stop_loss) if indicators["open"][-1] < pos.stop_loss else pos.stop_loss
                    self._close_position(i, fill_price, "STOP")
                    i -= 1
                    continue
            else:
                high = indicators["high"][-1]
                if high >= pos.stop_loss:
                    fill_price = max(indicators["open"][-1], pos.stop_loss) if indicators["open"][-1] > pos.stop_loss else pos.stop_loss
                    self._close_position(i, fill_price, "STOP")
                    i -= 1
                    continue

            # Get regime-specific params
            if pos.regime == "TREND":
                tp1_ratio = self.params["trend_tp1_ratio"]
                tp2_ratio = self.params["trend_tp2_ratio"]
                trailing_mult = self.params["trend_trailing_mult"]
                max_hold_bars = self.params["trend_max_hold_bars"]
            else:
                # Range regime: single TP (100%), no TP2, no trailing
                tp1_ratio = self.params["range_tp_ratio"]
                tp2_ratio = 0.0
                trailing_mult = 0.0
                max_hold_bars = self.params["range_max_hold_bars"]

            # Check TP1
            if not pos.tp1_taken:
                tp1_hit = (pos.direction > 0 and cur_price >= pos.tp1_price) or \
                          (pos.direction < 0 and cur_price <= pos.tp1_price)
                if tp1_hit:
                    tp1_lots = round(pos.volume * tp1_ratio, 2)
                    self._close_partial_position(i, tp1_lots, pos.tp1_price, "TP1")
                    pos.tp1_taken = True
                    pos.volume -= tp1_lots
                    # Move SL to breakeven (for trend), keep SL for range
                    if pos.regime == "TREND":
                        pos.stop_loss = pos.entry_price

            # Check TP2 (trend only)
            if pos.regime == "TREND" and pos.tp1_taken and not pos.tp2_taken:
                tp2_hit = (pos.direction > 0 and cur_price >= pos.tp2_price) or \
                          (pos.direction < 0 and cur_price <= pos.tp2_price)
                if tp2_hit:
                    self._close_position(i, pos.tp2_price, "TP2")
                    i -= 1
                    continue

            # Trailing (trend only, after TP1)
            if pos.regime == "TREND" and pos.tp1_taken and trailing_mult > 0:
                trail_dist = atr * trailing_mult
                if pos.direction > 0:
                    new_stop = pos.highest_price - trail_dist
                    if new_stop > pos.stop_loss:
                        pos.stop_loss = new_stop
                else:
                    new_stop = pos.lowest_price + trail_dist
                    if new_stop < pos.stop_loss:
                        pos.stop_loss = new_stop

            # Max hold bars
            bars_held = self.bars_processed - pos.entry_bar_index
            if bars_held >= max_hold_bars:
                self._close_position(i, cur_price, "MAX_HOLD")
                i -= 1
                continue

            i -= 1

    def _check_entries(self, indicators: Dict, tick: Dict):
        """Check for new entry signals"""
        if len(self.positions) >= self.params["max_positions"]:
            return

        regime_info = self.indicator_calc.check_regime(indicators)
        signal = regime_info.get("signal", 0)

        if signal != 0:
            entry_price = regime_info["entry_price"]
            atr = regime_info["atr"]
            regime = regime_info["regime"]

            self._open_position(signal, entry_price, atr, regime, tick["time"])

    def _open_position(self, direction: int, entry_price: float, atr: float, regime: str, entry_time: datetime):
        """Open new position with Phase 8h parameters (Trend + Range DC_Fast)"""
        # Position sizing
        equity = self.account.equity
        risk_cash = equity * (self.params["risk_pct"] / 100.0)

        if regime == "TREND":
            stop_mult = self.params["trend_atr_stop_mult"]
            tp1_mult = self.params["trend_tp1_r_mult"]
            tp2_mult = self.params["trend_tp2_r_mult"]
            tp1_ratio = self.params["trend_tp1_ratio"]
            tag = f"bo{self.params['trend_lookback']}"
        else:
            # Range regime (DC_Fast): TP=1.0ATR (100%), SL=1.0ATR
            stop_mult = self.params["range_atr_stop_mult"]
            tp1_mult = self.params["range_tp_r_mult"]
            tp2_mult = self.params["range_tp_r_mult"]  # Same as TP1 for range (single TP)
            tp1_ratio = self.params["range_tp_ratio"]  # 1.0 = full close
            tag = f"dc{self.params.get('range_dc_period', 10)}"

        stop_dist = atr * stop_mult
        stop_price = entry_price - direction * stop_dist
        loss_per_lot = stop_dist * self._get_tick_value()

        if loss_per_lot <= 0:
            return

        lots = risk_cash / loss_per_lot
        # Normalize to volume step
        vol_step = self.params.get("volume_step", 0.01)
        vol_min = self.params.get("volume_min", 0.01)
        vol_max = self.params.get("volume_max", 50.0)
        lots = round(lots / vol_step) * vol_step
        lots = max(vol_min, min(lots, vol_max))

        # Margin check
        margin_req = self._get_margin_required(lots, entry_price)
        if margin_req > self.account.free_margin * 0.9:
            self.logger.warning(f"Insufficient margin: req={margin_req:.2f}, free={self.account.free_margin:.2f}")
            return

        # Costs
        commission = lots * self.params["commission_per_lot"]
        slippage_cost = lots * self.params["slippage_points"] * self._get_tick_value()

        # TP prices
        tp1_price = entry_price + direction * (atr * tp1_mult)
        tp2_price = entry_price + direction * (atr * tp2_mult)

        # Create position
        pos = Position(
            ticket=self.next_ticket,
            symbol=self.params["symbol"],
            direction=direction,
            volume=lots,
            entry_price=entry_price,
            stop_loss=stop_price,
            tp1_price=tp1_price,
            tp2_price=tp2_price,
            entry_time=entry_time,
            entry_bar_index=self.bars_processed,
            highest_price=entry_price,
            lowest_price=entry_price,
            regime=regime,
            tag=tag,
            commission_paid=commission,
            realized_pnl=-commission - slippage_cost,
        )

        self.next_ticket += 1
        self.positions.append(pos)

        # Log
        self.logger.info(f"OPEN {regime} {'BUY' if direction > 0 else 'SELL'} {lots} lots @ {entry_price:.5f} "
                        f"SL={stop_price:.5f} TP1={tp1_price:.5f} TP2={tp2_price:.5f} ATR={atr:.5f}")

        self._log_trade("OPEN", pos, entry_price, lots, stop_price, tp1_price, -commission - slippage_cost)

    def _close_position(self, idx: int, price: float, reason: str):
        """Close position fully"""
        if idx < 0 or idx >= len(self.positions):
            return

        pos = self.positions[idx]
        pnl = (price - pos.entry_price) * pos.direction * pos.volume * self._get_tick_value()
        net_pnl = pnl + pos.swap_accum - pos.commission_paid

        pos.realized_pnl += net_pnl
        self.account.daily_pnl += net_pnl
        self.account.equity += net_pnl
        self.account.peak_equity = max(self.account.peak_equity, self.account.equity)

        # Check daily loss limit
        if self.account.daily_pnl <= -self.account.day_start_equity * (self.params["max_daily_loss_pct"] / 100.0):
            self.account.day_blocked = True

        # Check MDD
        dd_pct = (self.account.peak_equity - self.account.equity) / self.account.peak_equity * 100
        if dd_pct >= self.params["max_equity_dd_pct"]:
            self.account.mdd_halted = True

        self.logger.info(f"CLOSE {pos.regime} {'BUY' if pos.direction > 0 else 'SELL'} {pos.volume} lots @ {price:.5f} "
                        f"reason={reason} PnL={net_pnl:.2f} Equity={self.account.equity:.2f}")

        self._log_trade("CLOSE", pos, price, pos.volume, pos.stop_loss, 0, net_pnl)

        # Remove position
        self.positions.pop(idx)

    def _close_partial_position(self, idx: int, lots: float, price: float, reason: str):
        """Close position partially"""
        if idx < 0 or idx >= len(self.positions):
            return

        pos = self.positions[idx]
        if lots >= pos.volume:
            self._close_position(idx, price, reason)
            return

        pnl = (price - pos.entry_price) * pos.direction * lots * self._get_tick_value()
        net_pnl = pnl  # Simplified: no swap/commission allocation

        pos.realized_pnl += net_pnl
        pos.volume -= lots
        self.account.daily_pnl += net_pnl
        self.account.equity += net_pnl

        self.logger.info(f"PARTIAL {pos.regime} {'BUY' if pos.direction > 0 else 'SELL'} {lots} lots @ {price:.5f} "
                        f"reason={reason} PnL={net_pnl:.2f} Remain={pos.volume:.2f}")

        self._log_trade("PARTIAL", pos, price, lots, pos.stop_loss, 0, net_pnl)

    def _get_tick_value(self) -> float:
        """Get tick value for symbol"""
        info = self.mt5.get_symbol_info(self.params["symbol"])
        return info.get("tick_value", 1.0)

    def _get_margin_required(self, lots: float, price: float) -> float:
        """Calculate required margin (simplified)"""
        # In real implementation: mt5.order_calc_margin()
        leverage = self.params.get("leverage", 1000)
        contract_size = self.params.get("contract_size", 100)
        return (lots * contract_size * price) / leverage

    def _log_trade(self, action: str, pos: Position, price: float, volume: float, sl: float, tp: float, pnl: float):
        """Log trade to CSV"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "action": action,
            "ticket": pos.ticket,
            "symbol": pos.symbol,
            "direction": "BUY" if pos.direction > 0 else "SELL",
            "volume": volume,
            "price": price,
            "sl": sl,
            "tp": tp,
            "pnl": pnl,
            "equity": self.account.equity,
            "regime": pos.regime,
            "tag": pos.tag,
        }
        self.trade_log.append(log_entry)

    def _log_account_snapshot(self):
        """Log account snapshot"""
        self.logger.info(f"ACCOUNT SNAPSHOT: Equity={self.account.equity:.2f} "
                        f"Balance={self.account.balance:.2f} "
                        f"Positions={len(self.positions)} "
                        f"DailyPnL={self.account.daily_pnl:.2f} "
                        f"DD={(self.account.peak_equity-self.account.equity)/self.account.peak_equity*100:.2f}%")

    def get_statistics(self) -> Dict:
        """Get trading statistics"""
        if not self.trade_log:
            return {}

        df = pd.DataFrame(self.trade_log)
        closes = df[df["action"] == "CLOSE"]

        if len(closes) == 0:
            return {"total_trades": 0}

        wins = closes[closes["pnl"] > 0]
        losses = closes[closes["pnl"] <= 0]

        return {
            "total_trades": len(closes),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(closes) * 100,
            "total_pnl": closes["pnl"].sum(),
            "avg_win": wins["pnl"].mean() if len(wins) > 0 else 0,
            "avg_loss": losses["pnl"].mean() if len(losses) > 0 else 0,
            "profit_factor": abs(wins["pnl"].sum() / losses["pnl"].sum()) if losses["pnl"].sum() != 0 else float('inf'),
            "current_equity": self.account.equity,
            "max_drawdown_pct": (self.account.peak_equity - self.account.equity) / self.account.peak_equity * 100,
        }

def create_live_config(login: int, password: str, server: str, path: str = None) -> Dict:
    """Create live trading configuration"""
    return {
        "login": login,
        "password": password,
        "server": server,
        "path": path,
        "params": PHASE_8H_PARAMS.copy(),
    }

def run_paper_trading(duration_hours: int = 24, config: Dict = None):
    """Run paper trading for specified duration"""
    if config is None:
        config = {"params": PHASE_8H_PARAMS}

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('logs/paper_trading.log'),
            logging.StreamHandler()
        ]
    )

    # Connect to MT5
    mt5_conn = MT5Connector(
        login=config.get("login"),
        password=config.get("password"),
        server=config.get("server"),
        path=config.get("path")
    )

    if not mt5_conn.connect():
        logging.error("Failed to connect to MT5")
        return

    try:
        # Create engine
        engine = PaperTradingEngine(mt5_conn, config["params"])

        # Run loop
        end_time = datetime.now() + timedelta(hours=duration_hours)
        logging.info(f"Starting paper trading for {duration_hours} hours...")

        while datetime.now() < end_time:
            result = engine.run_once()
            if result["status"] == "ok":
                logging.debug(f"Bar processed: {result}")
            time.sleep(1)  # Check every second

        # Final stats
        stats = engine.get_statistics()
        logging.info(f"Paper trading completed. Stats: {json.dumps(stats, indent=2)}")

    finally:
        mt5_conn.disconnect()

if __name__ == "__main__":
    # Example usage (paper trading mode - no real orders)
    import argparse
    parser = argparse.ArgumentParser(description="OFSV3 Paper Trading")
    parser.add_argument("--hours", type=int, default=24, help="Duration in hours")
    parser.add_argument("--login", type=int, help="MT5 login")
    parser.add_argument("--password", type=str, help="MT5 password")
    parser.add_argument("--server", type=str, help="MT5 server")
    parser.add_argument("--path", type=str, help="MT5 terminal path")
    args = parser.parse_args()

    config = create_live_config(args.login, args.password, args.server, args.path) if args.login else {"params": PHASE_8H_PARAMS}
    run_paper_trading(args.hours, config)