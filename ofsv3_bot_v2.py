#!/usr/bin/env python3
"""
OFSV3 Trading Bot v2 - Improved Implementation
Based on video analysis of 12 Instagram Reels (306 flagged frames) + Phase 8f optimization

Key improvements from v1:
1. Regime detection (ADX-based trend vs range) like Phase 8f F1
2. Trend regime: Breakout + trailing stop + partial TP
3. Range regime: BB+RSI mean reversion + tight SL + full TP
4. Nanzin disabled by default (was causing losses)
5. Trailing stop after TP1
6. Fixed equity calculation
7. Stricter filters
"""

import yaml
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime, time
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============================================================
# 데이터 구조
# ============================================================

class SignalType(Enum):
    NONE = "none"
    LONG_ENTRY = "long_entry"
    SHORT_ENTRY = "short_entry"
    PARTIAL_TP = "partial_tp"
    FULL_EXIT = "full_exit"
    STOP_LOSS = "stop_loss"
    TRAILING_SL = "trailing_sl"
    MAX_HOLD = "max_hold"


class FilterState(Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class RegimeType(Enum):
    TREND = "trend"      # ADX >= 25
    RANGE = "range"      # ADX < 25
    UNKNOWN = "unknown"


@dataclass
class MarketData:
    """시장 데이터 (OHLCV + 지표)"""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    # 계산된 지표들
    adx: float = 0.0
    di_plus: float = 0.0
    di_minus: float = 0.0
    ema_fast: float = 0.0
    ema_slow: float = 0.0
    atr: float = 0.0
    mfi: float = 50.0
    volume_avg: float = 0.0
    # 볼륨 프로파일
    vah: float = 0.0
    val: float = 0.0
    poc: float = 0.0
    # 볼린저 밴드
    bb_upper: float = 0.0
    bb_lower: float = 0.0
    bb_middle: float = 0.0
    # 켈트너 채널
    kc_upper: float = 0.0
    kc_lower: float = 0.0
    kc_middle: float = 0.0
    # 돈치안 채널
    dc_upper: float = 0.0
    dc_lower: float = 0.0
    dc_middle: float = 0.0
    # RSI
    rsi: float = 50.0
    # 돌파 범위
    range_high: float = 0.0
    range_low: float = 0.0
    # 추세 품질 필터용
    adx_prev: float = 0.0


@dataclass
class Position:
    """포지션 정보"""
    side: str  # 'long' or 'short'
    entry_price: float
    size: float
    entry_time: datetime
    entry_id: str
    # 피라미딩
    level: int = 1
    avg_entry_price: float = 0.0
    total_size: float = 0.0
    # 청산 관리
    tp1_price: float = 0.0
    tp2_price: float = 0.0
    sl_price: float = 0.0
    initial_sl: float = 0.0
    trailing_distance: float = 0.0
    # 상태
    tp1_filled: bool = False
    tp2_filled: bool = False
    remaining_size: float = 0.0
    # 체결 기록 (부분 청산 추적용)
    fills: List[Dict] = field(default_factory=list)  # {'price':, 'size':, 'side':, 'type':}
    # 레짐
    regime: RegimeType = RegimeType.UNKNOWN
    max_hold_bars: int = 0
    bars_held: int = 0
    entry_atr: float = 0.0


@dataclass
class Order:
    """주문 정보"""
    side: str  # 'buy' or 'sell'
    order_type: str  # 'market', 'limit', 'stop'
    size: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    tag: str = ""
    timestamp: datetime = field(default_factory=datetime.now)


# ============================================================
# 파라미터 로더
# ============================================================

class Parameters:
    """트레이딩 파라미터 관리"""

    def __init__(self, yaml_path: str):
        with open(yaml_path, 'r', encoding='utf-8') as f:
            self.config = yaml.safe_load(f)
        self._validate()

    def _validate(self):
        required_sections = ['breakout', 'grid', 'lot_sizing', 'session', 'filters', 'risk', 'emotional_index', 'volume_profile']
        for section in required_sections:
            if section not in self.config:
                raise ValueError(f"Missing required section: {section}")

    def get(self, section: str, key: str, default=None):
        return self.config.get(section, {}).get(key, default)

    @property
    def breakout(self) -> dict:
        return self.config['breakout']

    @property
    def grid(self) -> dict:
        return self.config['grid']

    @property
    def lot_sizing(self) -> dict:
        return self.config['lot_sizing']

    @property
    def session(self) -> dict:
        return self.config['session']

    @property
    def filters(self) -> dict:
        return self.config['filters']

    @property
    def risk(self) -> dict:
        return self.config['risk']

    @property
    def emotional_index(self) -> dict:
        return self.config['emotional_index']

    @property
    def volume_profile(self) -> dict:
        return self.config['volume_profile']

    @property
    def symbols(self) -> dict:
        return self.config.get('symbols', {})

    @property
    def backtest(self) -> dict:
        return self.config.get('backtest', {})

    @property
    def regime_filters(self) -> dict:
        return self.config['filters'].get('regime_filters', {})


# ============================================================
# 지표 계산기
# ============================================================

class IndicatorCalculator:
    """기술적 지표 계산"""

    def __init__(self, params: Parameters):
        self.params = params
        self.adx_len = params.breakout['adx_length']
        self.adx_smooth = params.breakout['adx_smoothing']
        self.ema_fast = params.breakout['ema_fast']
        self.ema_slow = params.breakout['ema_slow']
        self.atr_period = params.breakout['atr_period']

    def calculate_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """모든 지표 계산하여 DataFrame에 추가"""
        df = df.copy()

        # EMA
        df['ema_fast'] = df['close'].ewm(span=self.ema_fast, adjust=False).mean()
        df['ema_slow'] = df['close'].ewm(span=self.ema_slow, adjust=False).mean()

        # ATR
        df['atr'] = self._calculate_atr(df, self.atr_period)

        # ADX/DMI
        adx_df = self._calculate_adx(df, self.adx_len, self.adx_smooth)
        df['adx'] = adx_df['adx']
        df['di_plus'] = adx_df['di_plus']
        df['di_minus'] = adx_df['di_minus']

        # MFI
        df['mfi'] = self._calculate_mfi(df, self.params.emotional_index.get('period', 7))

        # Volume Average
        df['volume_avg'] = df['volume'].rolling(window=20).mean()

        # 볼륨 프로파일 (세션 단위 간이 계산)
        df['vah'], df['val'], df['poc'] = self._calculate_vp_session(df)

        # 볼린저 밴드
        df['bb_middle'], df['bb_upper'], df['bb_lower'] = self._calculate_bollinger(df)

        # 켈트너 채널
        df['kc_middle'], df['kc_upper'], df['kc_lower'] = self._calculate_keltner(df)

        # 돈치안 채널
        df['dc_middle'], df['dc_upper'], df['dc_lower'] = self._calculate_donchian(df)

        # RSI
        df['rsi'] = self._calculate_rsi(df)

        return df

    def _calculate_atr(self, df: pd.DataFrame, period: int) -> pd.Series:
        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        return tr.rolling(window=period).mean()

    def _calculate_adx(self, df: pd.DataFrame, length: int, smoothing: int) -> pd.DataFrame:
        high = df['high']
        low = df['low']
        close = df['close']

        up_move = high - high.shift()
        down_move = low.shift() - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0)

        tr = self._calculate_atr(df, length)

        plus_di = 100 * (pd.Series(plus_dm, index=df.index).rolling(length).mean() / tr)
        minus_di = 100 * (pd.Series(minus_dm, index=df.index).rolling(length).mean() / tr)

        dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di)
        adx = dx.rolling(smoothing).mean()

        return pd.DataFrame({'adx': adx, 'di_plus': plus_di, 'di_minus': minus_di}, index=df.index)

    def _calculate_mfi(self, df: pd.DataFrame, period: int) -> pd.Series:
        typical_price = (df['high'] + df['low'] + df['close']) / 3
        money_flow = typical_price * df['volume']

        positive_flow = money_flow.where(typical_price > typical_price.shift(), 0)
        negative_flow = money_flow.where(typical_price < typical_price.shift(), 0)

        pos_mf = positive_flow.rolling(period).sum()
        neg_mf = negative_flow.rolling(period).sum()

        mfi = 100 - (100 / (1 + pos_mf / neg_mf))
        return mfi

    def _calculate_vp_session(self, df: pd.DataFrame) -> tuple:
        """세션 단위 볼륨 프로파일 간이 계산"""
        lookback = 50
        vah = df['high'].rolling(lookback).max()
        val = df['low'].rolling(lookback).min()
        poc = df['close'].rolling(lookback).median()
        return vah, val, poc

    def _calculate_bollinger(self, df: pd.DataFrame, period: int = 20, mult: float = 2.0) -> tuple:
        """볼린저 밴드 계산"""
        middle = df['close'].rolling(period).mean()
        std = df['close'].rolling(period).std()
        upper = middle + mult * std
        lower = middle - mult * std
        return middle, upper, lower

    def _calculate_keltner(self, df: pd.DataFrame, period: int = 20, mult: float = 2.0) -> tuple:
        """켈트너 채널 계산 (EMA + ATR)"""
        middle = df['close'].ewm(span=period, adjust=False).mean()
        atr = self._calculate_atr(df, period)
        upper = middle + mult * atr
        lower = middle - mult * atr
        return middle, upper, lower

    def _calculate_donchian(self, df: pd.DataFrame, period: int = 20) -> tuple:
        """돈치안 채널 계산 (High/Low)"""
        upper = df['high'].rolling(period).max()
        lower = df['low'].rolling(period).min()
        middle = (upper + lower) / 2
        return middle, upper, lower

    def _calculate_rsi(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Wilder RSI 계산"""
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)

        avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi


# ============================================================
# 필터 시스템
# ============================================================

class FilterSystem:
    """4필터 시스템 + 레짐 필터"""

    def __init__(self, params: Parameters):
        self.params = params
        self.enabled_filters = {
            'volume': params.filters['volume_filter']['enabled'],
            'trend': params.filters['trend_filter']['enabled'],
            'vp': params.filters['vp_filter']['enabled'],
            'emotion': params.filters['emotion_filter']['enabled'],
        }
        self.combination = params.filters.get('combination', 'WEIGHTED')
        self.min_filters = params.filters.get('min_filters_required', 2)
        self.filter_weights = params.filters.get('filter_weights', {
            'volume': 1.0, 'trend': 1.5, 'vp': 1.0, 'emotion': 1.0
        })

        # 임계값
        self.vol_mult = params.filters['volume_filter'].get('condition', '').replace('volume > avg_volume * ', '')
        try:
            self.vol_mult = float(self.vol_mult)
        except:
            self.vol_mult = 1.3

        self.ei_extreme_fear = params.filters['emotion_filter'].get('extreme_fear_threshold',
                                                                    params.emotional_index['extreme_fear_threshold'])
        self.ei_extreme_greed = params.filters['emotion_filter'].get('extreme_greed_threshold',
                                                                     params.emotional_index['extreme_greed_threshold'])
        self.vp_touch_pct = params.filters['vp_filter'].get('touch_threshold_pct',
                                                            params.volume_profile['vah_val_touch_threshold_pct']) / 100

        # 레짐 필터 임계값 (Phase 8f/8g)
        rf = params.regime_filters
        self.trend_adx_thresh = rf.get('trend_adx_threshold', 25.0)
        self.range_adx_max = rf.get('range_adx_max', 20.0)
        self.range_bb_width_min = rf.get('range_bb_width_min_pct', 0.005)
        self.range_rsi_oversold = rf.get('range_rsi_oversold', 25.0)
        self.range_rsi_overbought = rf.get('range_rsi_overbought', 75.0)
        self.trend_min_di_sep = rf.get('trend_min_di_separation', 5.0)
        self.trend_adx_slope_min = rf.get('trend_adx_slope_min', 0.0)
        self.trend_atr_min = rf.get('trend_atr_min', 0.0)
        self.trend_atr_max = rf.get('trend_atr_max', 1000.0)
        self.trend_adx_persistence = rf.get('trend_adx_persistence', 0.0)

        # Range filter type (keltner, donchian, bb_rsi, volatility)
        self.range_type = rf.get('range_type', 'bb_rsi')

        # Keltner params
        self.range_kc_period = rf.get('range_kc_period', 20)
        self.range_kc_mult = rf.get('range_kc_mult', 2.0)

        # Donchian params
        self.range_dc_period = rf.get('range_dc_period', 20)

        # Bollinger params
        self.range_bb_period = rf.get('range_bb_period', 20)
        self.range_bb_mult = rf.get('range_bb_mult', 2.0)

        # Volatility params
        self.range_atr_min = rf.get('range_atr_min', 3.0)
        self.range_atr_max = rf.get('range_atr_max', 15.0)

        # Common range params
        self.range_rsi_period = rf.get('range_rsi_period', 14)
        self.range_rsi_oversold = rf.get('range_rsi_oversold', 30.0)
        self.range_rsi_overbought = rf.get('range_rsi_overbought', 70.0)
        self.range_adx_max = rf.get('range_adx_max', 20.0)

    def detect_regime(self, md: MarketData) -> RegimeType:
        """ADX 기반 레짐 감지 (Phase 8f)"""
        if md.adx >= self.trend_adx_thresh:
            return RegimeType.TREND
        elif md.adx <= self.range_adx_max:
            return RegimeType.RANGE
        else:
            return RegimeType.UNKNOWN  # 20 < ADX < 25: 불확실 구간

    def check_range_filters(self, md: MarketData) -> bool:
        """횡보 레짐 전용 필터 - 타입별 (Keltner, Donchian, BB+RSI, Volatility)"""
        # ADX 필터 공통
        if md.adx > self.range_adx_max:
            logger.debug(f"  Range filter fail: ADX {md.adx:.1f} > {self.range_adx_max}")
            return False

        if self.range_type == 'keltner':
            # 켈트너 채널 터치 + RSI 극단
            kc_width = (md.kc_upper - md.kc_lower) / md.close if md.close > 0 else 0
            if kc_width < 0.001:  # 최소 폭
                return False

            touch_kc_lower = md.low <= md.kc_lower * 1.002 if md.kc_lower > 0 else False
            touch_kc_upper = md.high >= md.kc_upper * 0.998 if md.kc_upper > 0 else False

            if (touch_kc_lower and md.rsi <= self.range_rsi_oversold) or \
               (touch_kc_upper and md.rsi >= self.range_rsi_overbought):
                return True
            logger.debug(f"  Range filter fail: KC touch={touch_kc_lower or touch_kc_upper}, RSI={md.rsi:.1f}")
            return False

        elif self.range_type == 'donchian':
            # 돈치안 채널 터치 + RSI 극단
            dc_width = (md.dc_upper - md.dc_lower) / md.close if md.close > 0 else 0
            if dc_width < 0.001:
                return False

            touch_dc_lower = md.low <= md.dc_lower * 1.002 if md.dc_lower > 0 else False
            touch_dc_upper = md.high >= md.dc_upper * 0.998 if md.dc_upper > 0 else False

            if (touch_dc_lower and md.rsi <= self.range_rsi_oversold) or \
               (touch_dc_upper and md.rsi >= self.range_rsi_overbought):
                return True
            logger.debug(f"  Range filter fail: DC touch={touch_dc_lower or touch_dc_upper}, RSI={md.rsi:.1f}")
            return False

        elif self.range_type == 'volatility':
            # 순수 변동성 기반: ATR 범위 내 + RSI 극단
            if md.atr < self.range_atr_min or md.atr > self.range_atr_max:
                logger.debug(f"  Range filter fail: ATR {md.atr:.2f} not in [{self.range_atr_min}, {self.range_atr_max}]")
                return False

            if md.rsi <= self.range_rsi_oversold or md.rsi >= self.range_rsi_overbought:
                return True
            logger.debug(f"  Range filter fail: RSI {md.rsi:.1f} not extreme")
            return False

        else:  # bb_rsi (기존)
            # BB 폭 필터
            bb_width = (md.bb_upper - md.bb_lower) / md.close if md.close > 0 else 0
            if bb_width < self.range_bb_width_min:
                logger.debug(f"  Range filter fail: BB width {bb_width:.4f} < {self.range_bb_width_min}")
                return False

            # RSI 극단 필터
            if md.rsi > self.range_rsi_overbought or md.rsi < self.range_rsi_oversold:
                return True  # 평균회귀 진입 허용
            logger.debug(f"  Range filter fail: RSI {md.rsi:.1f} not in [{self.range_rsi_oversold}, {self.range_rsi_overbought}]")
            return False

    def check_all(self, md: MarketData) -> Dict[str, FilterState]:
        """모든 필터 체크"""
        results = {}

        # Volume Filter
        if self.enabled_filters['volume']:
            cond = md.volume > md.volume_avg * self.vol_mult
            results['volume'] = FilterState.PASS if cond else FilterState.FAIL
        else:
            results['volume'] = FilterState.UNKNOWN

        # Trend Filter
        if self.enabled_filters['trend']:
            adx_thresh = self.params.breakout['adx_threshold']
            cond = (md.adx >= adx_thresh and
                    (md.ema_fast != md.ema_slow))
            results['trend'] = FilterState.PASS if cond else FilterState.FAIL
        else:
            results['trend'] = FilterState.UNKNOWN

        # VP Filter (VAH/VAL/POC 터치)
        if self.enabled_filters['vp']:
            price = md.close
            touch_vah = abs(price - md.vah) / md.vah <= self.vp_touch_pct if md.vah > 0 else False
            touch_val = abs(price - md.val) / md.val <= self.vp_touch_pct if md.val > 0 else False
            touch_poc = abs(price - md.poc) / md.poc <= self.vp_touch_pct if md.poc > 0 else False
            cond = touch_vah or touch_val or touch_poc
            results['vp'] = FilterState.PASS if cond else FilterState.FAIL
        else:
            results['vp'] = FilterState.UNKNOWN

        # Emotion Filter
        if self.enabled_filters['emotion']:
            cond = (md.mfi <= self.ei_extreme_fear) or (md.mfi >= self.ei_extreme_greed)
            results['emotion'] = FilterState.PASS if cond else FilterState.FAIL
        else:
            results['emotion'] = FilterState.UNKNOWN

        return results

    def check_filters_for_direction(self, md: MarketData, direction: str, regime: RegimeType) -> bool:
        """방향/레짐별 필터 체크"""
        results = self.check_all(md)

        # 레짐별 필터 로직
        if regime == RegimeType.RANGE:
            # 횡보: BB+RSI 평균회귀
            if not self.check_range_filters(md):
                return False
            # BB 터치 필터 (VP 필터 대체 - VAH/VAL 데이터 없을 때)
            price = md.close
            touch_bb_lower = abs(price - md.bb_lower) / md.bb_lower <= 0.003 if md.bb_lower > 0 else False
            touch_bb_upper = abs(price - md.bb_upper) / md.bb_upper <= 0.003 if md.bb_upper > 0 else False
            if direction == 'long' and not touch_bb_lower:
                return False
            if direction == 'short' and not touch_bb_upper:
                return False
            # Range 레짐에서는 VP 필터, Volume 필터, Trend 필터 제외
            results['vp'] = FilterState.UNKNOWN
            results['volume'] = FilterState.UNKNOWN
            results['trend'] = FilterState.UNKNOWN
            # Range 레짐에서는 Emotion 필터도 완화 (RSI 극단만으로 충분)
            results['emotion'] = FilterState.PASS

        elif regime == RegimeType.TREND:
            # 추세: 트렌드 필터 방향 검증 (강화) + DI+/- 필터 + ATR 필터 + ADX 지속성
            if self.enabled_filters['trend']:
                adx_thresh = self.params.breakout['adx_threshold']
                if md.adx < adx_thresh:
                    return False
                if direction == 'long' and md.ema_fast <= md.ema_slow:
                    return False
                if direction == 'short' and md.ema_fast >= md.ema_slow:
                    return False
                # DI+/- 필터: 추세 방향 확인 (Phase 8f 강화)
                if direction == 'long' and md.di_plus <= md.di_minus:
                    return False
                if direction == 'short' and md.di_minus <= md.di_plus:
                    return False
                # ATR 필터: 너무 조용하거나 너무 변동성 큰 장 회피
                if md.atr < self.trend_atr_min or md.atr > self.trend_atr_max:
                    return False
                # ADX 지속성 필터: 이전 봉도 일정 수준 이상
                if md.adx_prev > 0 and md.adx_prev < self.trend_adx_persistence:
                    return False
        else:
            # 불확실 구간: 진입 안 함
            return False

        # 다른 필터들 (방향 무관)
        active = {k: v for k, v in results.items() if v != FilterState.UNKNOWN and k != 'trend'}
        if not active:
            return True

        passed = {k for k, v in active.items() if v == FilterState.PASS}

        # Range 레짐: 활성 필터가 1개뿐이면 min_filters 무시하고 통과
        effective_min_filters = self.min_filters
        if regime == RegimeType.RANGE and len(active) < self.min_filters:
            effective_min_filters = len(active)

        if self.combination == "AND":
            return len(passed) == len(active)
        elif self.combination == "OR":
            return len(passed) >= 1
        elif self.combination == "WEIGHTED":
            total_weight = sum(self.filter_weights.get(k, 1.0) for k in active)
            passed_weight = sum(self.filter_weights.get(k, 1.0) for k in passed)
            required_weight = total_weight * (effective_min_filters / len(active))
            if regime == RegimeType.RANGE:
                logger.debug(f"  WEIGHTED: active={active}, passed={passed}, total_w={total_weight}, passed_w={passed_weight}, required={required_weight}")
            return passed_weight >= required_weight

        return True


# ============================================================
# 세션 관리자
# ============================================================

class SessionManager:
    """거래 세션/시간 필터 관리"""

    def __init__(self, params: Parameters):
        self.params = params
        self.start_hour = params.session['start_hour']
        self.end_hour = params.session['end_hour']
        self.timezone = params.session['timezone']
        self.exclude_weekends = params.session['exclude_weekends']
        self.news_mode = params.session['news_filter_mode']

    def is_trading_time(self, dt: datetime) -> bool:
        """거래 가능 시간인지 확인"""
        if self.exclude_weekends and dt.weekday() >= 5:
            return False

        hour = dt.hour
        if hour < self.start_hour or hour >= self.end_hour:
            return False

        return True


# ============================================================
# 로트 계산기
# ============================================================

class LotCalculator:
    """자동 로트/피라미딩 계산"""

    def __init__(self, params: Parameters, symbol: str = "XAUUSD.s"):
        self.params = params
        self.symbol_info = params.symbols.get(symbol, {})
        self.multipliers = params.lot_sizing['level_multipliers']
        self.max_levels = params.lot_sizing['max_levels']
        self.base_lot_per_ref = params.lot_sizing['base_lot_per_ref']
        self.ref_balance = params.lot_sizing['reference_balance']
        self.initial_lot = params.lot_sizing['initial_lot']
        self.volume_step = self.symbol_info.get('volume_step', 0.01)
        self.volume_min = self.symbol_info.get('volume_min', 0.01)
        self.volume_max = self.symbol_info.get('volume_max', 100)
        self.margin_cap = params.lot_sizing['margin_cap_fraction']

    def calculate_base_lot(self, balance: float, auto_lot: bool = True) -> float:
        """기본 로트 계산"""
        if not auto_lot:
            return self.initial_lot

        ref = self.ref_balance if self.ref_balance > 0 else 50000
        base = self.base_lot_per_ref * balance / ref
        base = max(base, self.volume_min)
        return self._normalize_lot(base)

    def calculate_level_lot(self, base_lot: float, level: int) -> float:
        """피라미딩 레벨별 로트 계산"""
        idx = min(level, len(self.multipliers) - 1)
        idx = min(idx, self.max_levels - 1)
        raw_lot = base_lot * self.multipliers[idx]
        return self._normalize_lot(raw_lot)

    def _normalize_lot(self, lot: float) -> float:
        """로트 정규화 (틱 단위 반올림 + 클램프)"""
        if self.volume_step > 0:
            lot = round(lot / self.volume_step) * self.volume_step
        return max(self.volume_min, min(self.volume_max, lot))

    def check_margin(self, balance: float, required_margin: float) -> bool:
        """증거금 체크"""
        return required_margin <= balance * self.margin_cap


# ============================================================
# 그리드 관리자 (TP/SL 레벨용)
# ============================================================

class GridManager:
    """그리드 레벨 관리 (익절/손절 레벨 계산용)"""

    def __init__(self, params: Parameters):
        self.params = params
        self.atr_mult = params.grid['atr_multiplier']
        self.levels = params.grid['levels_per_side']
        self.min_spacing_ticks = params.grid['min_spacing_ticks']
        self.reset_on_touch = params.grid['reset_on_touch_without_breakout']
        self.recenter = params.grid['recenter_on_reset']

    def calculate_levels(self, center: float, atr: float, tick_size: float) -> Dict:
        """그리드 레벨 가격 계산"""
        spacing = max(atr * self.atr_mult, self.min_spacing_ticks * tick_size)

        levels = {}
        for i in range(1, self.levels + 1):
            upper = round((center + i * spacing) / tick_size) * tick_size
            lower = round((center - i * spacing) / tick_size) * tick_size
            levels[i] = {'upper': upper, 'lower': lower, 'touched': False}

        return {
            'center': center,
            'spacing': spacing,
            'levels': levels
        }


# ============================================================
# 메인 트레이딩 엔진 v2
# ============================================================

class OFSV3Engine:
    """OFSV3 메인 트레이딩 엔진 v2 (레짐 기반)"""

    def __init__(self, params_path: str, symbol: str = "XAUUSD.s"):
        self.params = Parameters(params_path)
        self.symbol = symbol
        self.symbol_info = self.params.symbols.get(symbol, {})
        self.tick_size = self.symbol_info.get('tick_size', 0.01)

        # 서브 시스템
        self.indicators = IndicatorCalculator(self.params)
        self.filters = FilterSystem(self.params)
        self.session = SessionManager(self.params)
        self.lot_calc = LotCalculator(self.params, symbol)
        self.grid = GridManager(self.params)

        # 상태
        self.position: Optional[Position] = None
        self.grid_state: Optional[Dict] = None
        self.pending_orders: List[Order] = []
        self.trade_history: List[Dict] = []
        self.equity = self.params.backtest.get('initial_equity', 50000)
        self.daily_pnl = 0.0
        self.max_daily_loss = self.params.risk['max_daily_loss_pct'] * self.equity

        # 파라미터
        self.breakout_len = self.params.breakout['breakout_length']
        self.tp_mult = self.params.breakout['tp_atr_multiplier']
        self.sl_mult = self.params.breakout['sl_atr_multiplier']
        self.qty_per_order = self.params.breakout['qty_per_order']

        # 레짐 파라미터 (Phase 8f/8g)
        rf = self.params.regime_filters
        self.trend_trail_mult = rf.get('trend_trailing_atr_mult', 4.0)
        self.trend_tp_r = rf.get('trend_tp_r_multiples', [(3.0, 0.4), (6.0, 0.6)])
        self.trend_max_hold = rf.get('trend_max_hold_bars', 150)
        self.range_sl_mult = rf.get('range_atr_stop_mult', 1.5)
        self.range_tp_r = rf.get('range_tp_r_multiples', [(2.0, 1.0)])
        self.range_max_hold = rf.get('range_max_hold_bars', 36)

        # TP2: ATR 기반 - config에서 두 번째 TP 레벨 사용
        self.use_tp2_atr = True
        self.tp1_atr_mult = self.trend_tp_r[0][0] if self.trend_tp_r else 3.0
        self.tp2_atr_mult = self.trend_tp_r[1][0] if len(self.trend_tp_r) > 1 else 6.0
        self.tp1_size_pct = self.trend_tp_r[0][1] if self.trend_tp_r else 0.4
        self.tp2_size_pct = self.trend_tp_r[1][1] if len(self.trend_tp_r) > 1 else 0.6

        # 난진 비활성화 (기본값: False)
        self.enable_nanzin = self.params.grid.get('enable_nanzin', False)

        logger.info(f"OFSV3 Engine v2 initialized for {symbol}")

    def prepare_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """데이터 전처리 및 지표 계산"""
        return self.indicators.calculate_all(df)

    def on_bar(self, md: MarketData, current_equity: float) -> List[Order]:
        """봉 마감 시 호출 - 메인 로직"""
        self.equity = current_equity
        orders = []

        # 1. 세션 필터
        if not self.session.is_trading_time(md.timestamp):
            return orders

        # 2. 일일 손실 한도 체크
        if self.daily_pnl <= -self.max_daily_loss:
            logger.warning("Daily loss limit reached")
            return orders

        # 3. 기존 포지션 관리 (청산 체크)
        orders.extend(self._manage_position(md))

        # 4. 새 진입 시그널 체크 (포지션 없을 때만)
        if self.position is None:
            orders.extend(self._check_entry(md))

        return orders

    def _check_entry(self, md: MarketData) -> List[Order]:
        """진입 조건 체크 (레짐별 분기)"""
        orders = []

        range_high = getattr(md, 'range_high', md.high)
        range_low = getattr(md, 'range_low', md.low)

        # 레짐 감지
        regime = self.filters.detect_regime(md)
        if regime == RegimeType.UNKNOWN:
            return orders  # 불확실 구간은 진입 안 함

        # 돌파 방향 판단
        bull_break = md.close > range_high
        bear_break = md.close < range_low

        # 횡보 레짐: 평균회귀 진입 (Keltner/Donchian/BB/Volatility)
        if regime == RegimeType.RANGE:
            orders.extend(self._check_range_entry(md, regime))

        # 추세 레짐: 브레이크아웃 진입
        if regime == RegimeType.TREND:
            if bull_break or bear_break:
                if bull_break:
                    if self._check_filters_for_direction(md, 'long', regime):
                        orders.extend(self._enter_long(md, range_high, regime))
                elif bear_break:
                    if self._check_filters_for_direction(md, 'short', regime):
                        orders.extend(self._enter_short(md, range_low, regime))

        return orders

    def _check_range_entry(self, md: MarketData, regime: RegimeType) -> List[Order]:
        """횡보 레짐: 채널 터치 + RSI 평균회귀 진입 (타입별)"""
        orders = []

        range_type = self.filters.range_type

        if range_type == 'keltner':
            # 켈트너 채널 터치
            touch_lower = md.low <= md.kc_lower * 1.002 if md.kc_lower > 0 else False
            touch_upper = md.high >= md.kc_upper * 0.998 if md.kc_upper > 0 else False
            ref_long = md.kc_lower
            ref_short = md.kc_upper

        elif range_type == 'donchian':
            # 돈치안 채널 터치
            touch_lower = md.low <= md.dc_lower * 1.002 if md.dc_lower > 0 else False
            touch_upper = md.high >= md.dc_upper * 0.998 if md.dc_upper > 0 else False
            ref_long = md.dc_lower
            ref_short = md.dc_upper

        elif range_type == 'volatility':
            # 변동성 기반: RSI 극단 + ATR 범위 내
            touch_lower = md.rsi <= self.filters.range_rsi_oversold
            touch_upper = md.rsi >= self.filters.range_rsi_overbought
            ref_long = md.close
            ref_short = md.close

        else:  # bb_rsi
            # 볼린저 밴드 터치
            touch_lower = (md.close <= md.bb_lower * 1.003) and (md.close >= md.bb_lower * 0.997) if md.bb_lower > 0 else False
            touch_upper = (md.close >= md.bb_upper * 0.997) and (md.close <= md.bb_upper * 1.003) if md.bb_upper > 0 else False
            ref_long = md.bb_lower
            ref_short = md.bb_upper

        # 롱: 하단 터치 + RSI 과매도
        sig_long = touch_lower and (md.rsi <= self.filters.range_rsi_oversold)
        # 숏: 상단 터치 + RSI 과매수
        sig_short = touch_upper and (md.rsi >= self.filters.range_rsi_overbought)

        # DEBUG
        if sig_long or sig_short:
            if not hasattr(self, '_range_signal_count'):
                self._range_signal_count = 0
            self._range_signal_count += 1
            logger.info(f"RANGE SIGNAL [{range_type}]: {'LONG' if sig_long else 'SHORT'} rsi={md.rsi:.1f} close={md.close:.2f} pos={self.position is not None}")
            filter_result = self._check_filters_for_direction(md, 'long' if sig_long else 'short', regime)
            logger.info(f"  Filter check: {filter_result}")

        if sig_long:
            if self._check_filters_for_direction(md, 'long', regime):
                orders.extend(self._enter_long(md, ref_long, regime))
        elif sig_short:
            if self._check_filters_for_direction(md, 'short', regime):
                orders.extend(self._enter_short(md, ref_short, regime))

        return orders

    def _check_filters_for_direction(self, md: MarketData, direction: str, regime: RegimeType) -> bool:
        """방향/레짐별 필터 체크"""
        return self.filters.check_filters_for_direction(md, direction, regime)

    def _enter_long(self, md: MarketData, ref_price: float, regime: RegimeType) -> List[Order]:
        """롱 진입"""
        orders = []

        base_lot = self.lot_calc.calculate_base_lot(self.equity, auto_lot=True)
        size = self.qty_per_order * base_lot

        entry_price = round(ref_price / self.tick_size) * self.tick_size
        atr = md.atr if md.atr > 0 else (ref_price * 0.01)

        # 레짐별 TP/SL 설정
        if regime == RegimeType.TREND:
            # 추세: 와이드 스탑, 트레일링, 부분 익절 (TP1=3.0ATR 40%, TP2=6.0ATR 60%)
            tp1 = round((entry_price + atr * self.tp1_atr_mult) / self.tick_size) * self.tick_size
            sl = round((entry_price - atr * self.sl_mult) / self.tick_size) * self.tick_size
            trailing_dist = atr * self.trend_trail_mult
            max_hold = self.trend_max_hold
            # TP2: ATR 기반
            tp2 = round((entry_price + atr * self.tp2_atr_mult) / self.tick_size) * self.tick_size
            tp2_size_pct = self.tp2_size_pct
        else:
            # 횡보: 타이트 스탑, 트레일링 없음, 전량 익절 (2.0 ATR)
            tp1 = round((entry_price + atr * self.range_tp_r[0][0]) / self.tick_size) * self.tick_size
            sl = round((entry_price - atr * self.range_sl_mult) / self.tick_size) * self.tick_size
            trailing_dist = 0  # 트레일링 없음
            max_hold = self.range_max_hold
            tp2 = tp1  # 횡보는 TP2 없음
            tp2_size_pct = 0.0

        self.grid_state = self.grid.calculate_levels(entry_price, atr, self.tick_size)

        self.position = Position(
            side='long',
            entry_price=entry_price,
            size=size,
            entry_time=md.timestamp,
            entry_id=f"BO_L_{md.timestamp.strftime('%H%M%S')}",
            avg_entry_price=entry_price,
            total_size=size,
            tp1_price=tp1,
            tp2_price=tp2,
            sl_price=sl,
            initial_sl=sl,
            trailing_distance=trailing_dist,
            remaining_size=size,
            regime=regime,
            max_hold_bars=max_hold,
            entry_atr=atr,
            fills=[{'price': entry_price, 'size': size, 'side': 'buy', 'type': 'entry'}]
        )

        # 진입 주문
        orders.append(Order(
            side='buy', order_type='market', size=size,
            tag=self.position.entry_id, timestamp=md.timestamp
        ))
        # TP1 주문 (추세: tp1_size_pct%, 횡보: 100%)
        tp1_size = size * self.tp1_size_pct if regime == RegimeType.TREND else size
        orders.append(Order(
            side='sell', order_type='limit', size=tp1_size, price=tp1,
            tag=f"{self.position.entry_id}_TP1", timestamp=md.timestamp
        ))
        # TP2 주문 (추세만: ATR 기반)
        if regime == RegimeType.TREND and self.use_tp2_atr:
            tp2_size = size * tp2_size_pct
            orders.append(Order(
                side='sell', order_type='limit', size=tp2_size, price=tp2,
                tag=f"{self.position.entry_id}_TP2", timestamp=md.timestamp
            ))
        # SL 주문
        orders.append(Order(
            side='sell', order_type='stop', size=size, stop_price=sl,
            tag=f"{self.position.entry_id}_SL", timestamp=md.timestamp
        ))

        logger.info(f"LONG ENTRY [{regime.value}]: {size} @ {entry_price}, TP1={tp1}({atr*self.tp1_atr_mult:.1f}), TP2={tp2}({atr*self.tp2_atr_mult:.1f}), SL={sl}({atr*self.sl_mult:.1f}), trail={trailing_dist:.2f}")
        return orders

    def _enter_short(self, md: MarketData, ref_price: float, regime: RegimeType) -> List[Order]:
        """숏 진입"""
        orders = []

        base_lot = self.lot_calc.calculate_base_lot(self.equity, auto_lot=True)
        size = self.qty_per_order * base_lot

        entry_price = round(ref_price / self.tick_size) * self.tick_size
        atr = md.atr if md.atr > 0 else (ref_price * 0.01)

        if regime == RegimeType.TREND:
            tp1 = round((entry_price - atr * self.tp1_atr_mult) / self.tick_size) * self.tick_size
            sl = round((entry_price + atr * self.sl_mult) / self.tick_size) * self.tick_size
            trailing_dist = atr * self.trend_trail_mult
            max_hold = self.trend_max_hold
            # TP2: ATR 기반
            tp2 = round((entry_price - atr * self.tp2_atr_mult) / self.tick_size) * self.tick_size
            tp2_size_pct = self.tp2_size_pct
        else:
            tp1 = round((entry_price - atr * self.range_tp_r[0][0]) / self.tick_size) * self.tick_size
            sl = round((entry_price + atr * self.range_sl_mult) / self.tick_size) * self.tick_size
            trailing_dist = 0
            max_hold = self.range_max_hold
            tp2 = tp1
            tp2_size_pct = 0.0

        self.grid_state = self.grid.calculate_levels(entry_price, atr, self.tick_size)

        self.position = Position(
            side='short',
            entry_price=entry_price,
            size=size,
            entry_time=md.timestamp,
            entry_id=f"BO_S_{md.timestamp.strftime('%H%M%S')}",
            avg_entry_price=entry_price,
            total_size=size,
            tp1_price=tp1,
            tp2_price=tp2,
            sl_price=sl,
            initial_sl=sl,
            trailing_distance=trailing_dist,
            remaining_size=size,
            regime=regime,
            max_hold_bars=max_hold,
            entry_atr=atr,
            fills=[{'price': entry_price, 'size': size, 'side': 'sell', 'type': 'entry'}]
        )

        orders.append(Order(
            side='sell', order_type='market', size=size,
            tag=self.position.entry_id, timestamp=md.timestamp
        ))
        tp1_size = size * self.tp1_size_pct if regime == RegimeType.TREND else size
        orders.append(Order(
            side='buy', order_type='limit', size=tp1_size, price=tp1,
            tag=f"{self.position.entry_id}_TP1", timestamp=md.timestamp
        ))
        if regime == RegimeType.TREND and self.use_tp2_atr:
            tp2_size = size * tp2_size_pct
            orders.append(Order(
                side='buy', order_type='limit', size=tp2_size, price=tp2,
                tag=f"{self.position.entry_id}_TP2", timestamp=md.timestamp
            ))
        orders.append(Order(
            side='buy', order_type='stop', size=size, stop_price=sl,
            tag=f"{self.position.entry_id}_SL", timestamp=md.timestamp
        ))

        logger.info(f"SHORT ENTRY [{regime.value}]: {size} @ {entry_price}, TP1={tp1}({atr*self.tp1_atr_mult:.1f}), TP2={tp2}({atr*self.tp2_atr_mult:.1f}), SL={sl}({atr*self.sl_mult:.1f}), trail={trailing_dist:.2f}")
        return orders

    def _manage_position(self, md: MarketData) -> List[Order]:
        """포지션 관리 (청산, 트레일링, 최대 보유)"""
        if not self.position:
            return []

        orders = []
        pos = self.position

        # 보유 봉 수 증가
        pos.bars_held += 1

        # 최대 보유 기간 체크
        if pos.max_hold_bars > 0 and pos.bars_held >= pos.max_hold_bars:
            orders.append(Order(
                side='sell' if pos.side == 'long' else 'buy',
                order_type='market', size=pos.remaining_size,
                tag=f"{pos.entry_id}_MAX_HOLD", timestamp=md.timestamp
            ))
            self._close_position(md, 'MAX_HOLD')
            return orders

        # 손절 체크 (트레일링 스탑 적용된 가격 사용) - 남은 수량이 있을 때만
        if pos.remaining_size > 0:
            if pos.side == 'long' and md.low <= pos.sl_price:
                orders.append(Order(
                    side='sell', order_type='market', size=pos.remaining_size,
                    tag=f"{pos.entry_id}_SL_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.sl_price, 'size': pos.remaining_size, 'side': 'sell', 'type': 'sl'})
                self._close_position(md, 'STOP_LOSS')
                return orders

            if pos.side == 'short' and md.high >= pos.sl_price:
                orders.append(Order(
                    side='buy', order_type='market', size=pos.remaining_size,
                    tag=f"{pos.entry_id}_SL_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.sl_price, 'size': pos.remaining_size, 'side': 'buy', 'type': 'sl'})
                self._close_position(md, 'STOP_LOSS')
                return orders

        # 1차 익절 체크 (TP1)
        if not pos.tp1_filled:
            if pos.side == 'long' and md.high >= pos.tp1_price:
                tp1_size = pos.total_size * self.tp1_size_pct if pos.regime == RegimeType.TREND else pos.total_size
                orders.append(Order(
                    side='sell', order_type='market', size=tp1_size,
                    tag=f"{pos.entry_id}_TP1_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.tp1_price, 'size': tp1_size, 'side': 'sell', 'type': 'tp1'})
                pos.tp1_filled = True
                pos.remaining_size -= tp1_size
                # SL을 진입가로 이동 (BE)
                pos.sl_price = pos.avg_entry_price
                logger.info(f"TP1 HIT: {pos.side} [{pos.regime.value}] remaining={pos.remaining_size}")

            elif pos.side == 'short' and md.low <= pos.tp1_price:
                tp1_size = pos.total_size * self.tp1_size_pct if pos.regime == RegimeType.TREND else pos.total_size
                orders.append(Order(
                    side='buy', order_type='market', size=tp1_size,
                    tag=f"{pos.entry_id}_TP1_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.tp1_price, 'size': tp1_size, 'side': 'buy', 'type': 'tp1'})
                pos.tp1_filled = True
                pos.remaining_size -= tp1_size
                pos.sl_price = pos.avg_entry_price
                logger.info(f"TP1 HIT: {pos.side} [{pos.regime.value}] remaining={pos.remaining_size}")

        # 2차 익절 체크 (TP2 - ATR 기반)
        if pos.tp1_filled and not pos.tp2_filled and pos.regime == RegimeType.TREND and self.use_tp2_atr:
            if pos.side == 'long' and md.high >= pos.tp2_price:
                tp2_size = pos.total_size * self.tp2_size_pct
                orders.append(Order(
                    side='sell', order_type='market', size=tp2_size,
                    tag=f"{pos.entry_id}_TP2_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.tp2_price, 'size': tp2_size, 'side': 'sell', 'type': 'tp2'})
                pos.tp2_filled = True
                pos.remaining_size -= tp2_size
                logger.info(f"TP2 HIT ({self.tp2_atr_mult}ATR): {pos.side} remaining={pos.remaining_size}")
                # 남은 수량이 없으면 포지션 청산
                if pos.remaining_size <= 0:
                    self._close_position(md, 'TP2_FULL')
                    return orders

            elif pos.side == 'short' and md.low <= pos.tp2_price:
                tp2_size = pos.total_size * self.tp2_size_pct
                orders.append(Order(
                    side='buy', order_type='market', size=tp2_size,
                    tag=f"{pos.entry_id}_TP2_HIT", timestamp=md.timestamp
                ))
                pos.fills.append({'price': pos.tp2_price, 'size': tp2_size, 'side': 'buy', 'type': 'tp2'})
                pos.tp2_filled = True
                pos.remaining_size -= tp2_size
                logger.info(f"TP2 HIT ({self.tp2_atr_mult}ATR): {pos.side} remaining={pos.remaining_size}")
                if pos.remaining_size <= 0:
                    self._close_position(md, 'TP2_FULL')
                    return orders

        # 트레일링 스탑 업데이트 (TP1 후, 추세 레짐만)
        if pos.tp1_filled and pos.trailing_distance > 0 and pos.regime == RegimeType.TREND:
            if pos.side == 'long':
                new_sl = md.close - pos.trailing_distance
                if new_sl > pos.sl_price:
                    pos.sl_price = round(new_sl / self.tick_size) * self.tick_size
            else:
                new_sl = md.close + pos.trailing_distance
                if new_sl < pos.sl_price:
                    pos.sl_price = round(new_sl / self.tick_size) * self.tick_size

        return orders

    def _close_position(self, md: MarketData, reason: str):
        """포지션 청산 - 모든 체결 기록으로부터 PnL 계산"""
        if not self.position:
            return

        pos = self.position
        exit_price = md.close

        # 남은 수량이 있으면 마지막 청산 체결 기록 추가
        if pos.remaining_size > 0:
            if pos.side == 'long':
                pos.fills.append({'price': exit_price, 'size': pos.remaining_size, 'side': 'sell', 'type': reason.lower()})
            else:
                pos.fills.append({'price': exit_price, 'size': pos.remaining_size, 'side': 'buy', 'type': reason.lower()})

        # 모든 체결로부터 PnL 계산
        entry_fills = [f for f in pos.fills if f['type'] == 'entry']
        exit_fills = [f for f in pos.fills if f['type'] != 'entry']

        if not entry_fills or not exit_fills:
            logger.warning(f"No valid fills for position {pos.entry_id}")
            self.position = None
            self.grid_state = None
            return

        entry_price = entry_fills[0]['price']
        total_entry_size = sum(f['size'] for f in entry_fills)
        contract_size = self.symbol_info.get('contract_size', 100)

        # 각 청산 체결별 PnL 계산
        total_pnl = 0.0
        total_exit_size = 0.0
        for ef in exit_fills:
            if pos.side == 'long':
                pnl = (ef['price'] - entry_price) * ef['size'] * contract_size
            else:
                pnl = (entry_price - ef['price']) * ef['size'] * contract_size
            total_pnl += pnl
            total_exit_size += ef['size']

        # 수수료 (총 진입+청산 수량 기준)
        commission = self.params.backtest.get('commission_per_lot', 5.0) * (total_entry_size + total_exit_size)
        total_pnl -= commission

        # 슬리피지
        slippage = self.params.backtest.get('slippage_ticks', 1) * self.tick_size * (total_entry_size + total_exit_size)
        total_pnl -= slippage

        self.equity += total_pnl
        self.daily_pnl += total_pnl

        self.trade_history.append({
            'entry_id': pos.entry_id,
            'side': pos.side,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'size': total_entry_size,
            'entry_time': pos.entry_time,
            'exit_time': md.timestamp,
            'pnl': total_pnl,
            'reason': reason,
            'regime': pos.regime.value
        })

        logger.info(f"POSITION CLOSED: {pos.side} [{pos.regime.value}] PnL={total_pnl:.2f} reason={reason} equity={self.equity:.2f}")
        self.position = None
        self.grid_state = None

    def get_status(self) -> Dict:
        """현재 상태 반환"""
        return {
            'equity': self.equity,
            'daily_pnl': self.daily_pnl,
            'position': {
                'side': self.position.side,
                'size': self.position.total_size,
                'avg_entry': self.position.avg_entry_price,
                'level': self.position.level,
                'tp1_filled': self.position.tp1_filled,
                'regime': self.position.regime.value,
                'bars_held': self.position.bars_held
            } if self.position else None,
            'grid_active': self.grid_state is not None,
            'trade_count': len(self.trade_history)
        }


# ============================================================
# 백테스트 러너
# ============================================================

class BacktestRunner:
    """백테스트 실행기"""

    def __init__(self, params_path: str, symbol: str = "XAUUSD.s"):
        self.engine = OFSV3Engine(params_path, symbol)
        self.params = self.engine.params
        self.breakout_len = self.params.breakout['breakout_length']

    def run(self, df: pd.DataFrame) -> Dict:
        """백테스트 실행"""
        df = self.engine.prepare_data(df)

        # 돌파 범위 미리 계산
        df['range_high'] = df['high'].shift(1).rolling(self.breakout_len).max()
        df['range_low'] = df['low'].shift(1).rolling(self.breakout_len).min()

        equity_curve = []
        trades = []

        prev_adx = 0.0
        for i, row in df.iterrows():
            md = MarketData(
                timestamp=row.name if isinstance(row.name, datetime) else pd.Timestamp(row.name),
                open=row['open'], high=row['high'], low=row['low'],
                close=row['close'], volume=row['volume'],
                adx=row.get('adx', 0), di_plus=row.get('di_plus', 0),
                di_minus=row.get('di_minus', 0), ema_fast=row.get('ema_fast', 0),
                ema_slow=row.get('ema_slow', 0), atr=row.get('atr', 0),
                mfi=row.get('mfi', 50), volume_avg=row.get('volume_avg', 0),
                vah=row.get('vah', 0), val=row.get('val', 0), poc=row.get('poc', 0),
                bb_upper=row.get('bb_upper', 0), bb_lower=row.get('bb_lower', 0),
                bb_middle=row.get('bb_middle', 0),
                kc_upper=row.get('kc_upper', 0), kc_lower=row.get('kc_lower', 0),
                kc_middle=row.get('kc_middle', 0),
                dc_upper=row.get('dc_upper', 0), dc_lower=row.get('dc_lower', 0),
                dc_middle=row.get('dc_middle', 0),
                rsi=row.get('rsi', 50),
                range_high=row.get('range_high', 0),
                range_low=row.get('range_low', 0),
                adx_prev=prev_adx
            )
            prev_adx = row.get('adx', 0)

            current_equity = self.engine.equity
            orders = self.engine.on_bar(md, current_equity)

            # 주문 체결 시뮬레이션
            for order in orders:
                self._simulate_fill(order, md)

            equity_curve.append({
                'timestamp': md.timestamp,
                'equity': self.engine.equity,
                'daily_pnl': self.engine.daily_pnl
            })

        trades_df = pd.DataFrame(self.engine.trade_history)
        equity_df = pd.DataFrame(equity_curve)

        return {
            'trades': trades_df,
            'equity_curve': equity_df,
            'final_equity': self.engine.equity,
            'total_trades': len(trades_df),
            'win_rate': len(trades_df[trades_df['pnl'] > 0]) / len(trades_df) if len(trades_df) > 0 else 0,
            'total_pnl': trades_df['pnl'].sum() if len(trades_df) > 0 else 0,
            'max_drawdown': self._calc_max_dd(equity_df['equity']) if len(equity_df) > 0 else 0,
            'status': self.engine.get_status()
        }

    def _simulate_fill(self, order: Order, md: MarketData):
        """주문 체결 시뮬레이션 - equity 업데이트는 _close_position에서 수행"""
        # 이 백테스트에서는 포지션 관리 로직에서 이미 체결 기록을 추가하므로
        # 여기서는 별도 처리가 필요 없음 (주문 생성만 확인용)
        pass

    def _calc_max_dd(self, equity: pd.Series) -> float:
        """최대 낙폭 계산"""
        peak = equity.expanding().max()
        dd = (equity - peak) / peak
        return abs(dd.min())


# ============================================================
# 메인 실행
# ============================================================

if __name__ == "__main__":
    import sys

    params_path = "trading_rules_optimized.yaml"

    # 실제 데이터 로드
    df = pd.read_csv('data/processed/GOLD_M15.csv', parse_dates=['open_time'], index_col='open_time')
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'avg_spread_points']

    print(f"Data: {df.shape}, {df.index[0]} to {df.index[-1]}")

    # 백테스트 실행
    runner = BacktestRunner(params_path, "XAUUSD.s")
    results = runner.run(df)

    print("\n=== BACKTEST RESULTS (v2) ===")
    print(f"Final Equity: ${results['final_equity']:,.2f}")
    print(f"Total Trades: {results['total_trades']}")
    print(f"Win Rate: {results['win_rate']*100:.1f}%")
    print(f"Total PnL: ${results['total_pnl']:,.2f}")
    print(f"Max Drawdown: {results['max_drawdown']*100:.2f}%")

    if len(results['trades']) > 0:
        trades = results['trades']
        print(f"\nTrades by Regime:")
        print(trades['regime'].value_counts())
        print(f"\nPnL by Regime:")
        print(trades.groupby('regime')['pnl'].agg(['sum', 'mean', 'count']))
        print(f"\nWin Rate by Regime:")
        for regime in trades['regime'].unique():
            rtrades = trades[trades['regime'] == regime]
            wr = len(rtrades[rtrades['pnl'] > 0]) / len(rtrades) * 100
            print(f"  {regime}: {wr:.1f}% ({len(rtrades)} trades)")

        print("\nRecent Trades:")
        print(trades.tail(10)[['side', 'regime', 'entry_price', 'exit_price', 'size', 'pnl', 'reason']].to_string())

        # DEBUG: Range regime stats
        if hasattr(runner.engine, '_range_bar_count'):
            print(f"\nDEBUG Range Regime: bars={runner.engine._range_bar_count}, signals={runner.engine._range_signal_count}")