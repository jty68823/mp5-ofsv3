#!/usr/bin/env python3
"""
OFSV3 Trading Bot - Complete Implementation
Based on video analysis of 12 Instagram Reels (306 flagged frames)
Algorithm spec: algorithm_spec.md
Parameters: trading_rules_resolved.yaml

이 봇은 백테스트 및 페이퍼 트레이딩용입니다. 실전 적용 전 충분한 검증 필요.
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
    NANZIN_ADD = "nanzin_add"
    GRID_TOUCH = "grid_touch"
    GRID_RESET = "grid_reset"


class FilterState(Enum):
    PASS = "pass"
    FAIL = "fail"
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
    # 돌파 범위
    range_high: float = 0.0
    range_low: float = 0.0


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
    # 상태
    tp1_filled: bool = False
    tp2_filled: bool = False
    remaining_size: float = 0.0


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
        # 실제로는 틱 데이터 필요. 여기서는 최근 N봉 기준 근사치
        lookback = 50  # 세션당 봉 수 추정
        vah = df['high'].rolling(lookback).max()
        val = df['low'].rolling(lookback).min()
        poc = df['close'].rolling(lookback).median()
        return vah, val, poc


# ============================================================
# 필터 시스템
# ============================================================

class FilterSystem:
    """4필터 시스템"""

    def __init__(self, params: Parameters):
        self.params = params
        self.enabled_filters = {
            'volume': params.filters['volume_filter']['enabled'],
            'trend': params.filters['trend_filter']['enabled'],
            'vp': params.filters['vp_filter']['enabled'],
            'emotion': params.filters['emotion_filter']['enabled'],
        }
        self.combination = params.filters.get('combination', 'AND')
        self.min_filters = params.filters.get('min_filters_required', 4)
        self.filter_weights = params.filters.get('filter_weights', {
            'volume': 1.0, 'trend': 1.0, 'vp': 1.0, 'emotion': 1.0
        })

        # 임계값 (필터별 오버라이드 가능)
        vol_cond = params.filters['volume_filter'].get('condition', '')
        self.vol_mult = 1.2  # 기본값, condition에서 파싱 가능

        self.ei_extreme_fear = params.filters['emotion_filter'].get('extreme_fear_threshold',
                                                                    params.emotional_index['extreme_fear_threshold'])
        self.ei_extreme_greed = params.filters['emotion_filter'].get('extreme_greed_threshold',
                                                                     params.emotional_index['extreme_greed_threshold'])
        self.vp_touch_pct = params.filters['vp_filter'].get('touch_threshold_pct',
                                                            params.volume_profile['vah_val_touch_threshold_pct']) / 100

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
            # 방향별 조건: 롱이면 EMA fast > slow, 숏이면 반대
            # 여기서는 방향을 모르므로 둘 중 하나라도 맞으면 통과 (진입 시 재확인)
            cond = (md.adx >= adx_thresh and
                    (md.ema_fast != md.ema_slow))  # 최소한 추세가 있어야 함
            results['trend'] = FilterState.PASS if cond else FilterState.FAIL
        else:
            results['trend'] = FilterState.UNKNOWN

        # VP Filter (VAH/VAL/POC 터치)
        if self.enabled_filters['vp']:
            price = md.close
            touch_vah = abs(price - md.vah) / md.vah <= self.vp_touch_pct
            touch_val = abs(price - md.val) / md.val <= self.vp_touch_pct
            touch_poc = abs(price - md.poc) / md.poc <= self.vp_touch_pct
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

    def all_pass(self, md: MarketData) -> bool:
        """필터 통과 여부 (결합 방식에 따라)"""
        results = self.check_all(md)
        active = {k: v for k, v in results.items() if v != FilterState.UNKNOWN}
        if not active:
            return True

        passed = {k for k, v in active.items() if v == FilterState.PASS}

        if self.combination == "AND":
            return len(passed) == len(active)
        elif self.combination == "OR":
            return len(passed) >= 1
        elif self.combination == "WEIGHTED":
            # 가중치 합계로 판단
            total_weight = sum(self.filter_weights.get(k, 1.0) for k in active)
            passed_weight = sum(self.filter_weights.get(k, 1.0) for k in passed)
            required_weight = total_weight * (self.min_filters / len(active))
            return passed_weight >= required_weight
        else:
            return all(v == FilterState.PASS for v in active.values())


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
        # 주말 체크
        if self.exclude_weekends and dt.weekday() >= 5:
            return False

        # 시간 체크 (GMT+9 기준)
        hour = dt.hour
        if hour < self.start_hour or hour >= self.end_hour:
            return False

        return True

    def is_news_blackout(self, dt: datetime) -> bool:
        """경제지표 발표 시간인지 확인 (구현 필요)"""
        # 실제로는 경제 캘린더 API 연동 필요
        # 현재는 모드에 따라 기본 동작만
        if self.news_mode == "avoid":
            # 주요 발표 시간대 추정 (예: 21:30, 23:00 UTC 등)
            pass
        return False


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
# 그리드 관리자
# ============================================================

class GridManager:
    """그리드 레벨 관리"""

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

    def check_touch(self, grid: Dict, high: float, low: float) -> Optional[Dict]:
        """가격 터치 체크 (상단 우선 검사)"""
        for level_num, lvl in grid['levels'].items():
            if not lvl['touched']:
                if high >= lvl['upper']:
                    lvl['touched'] = True
                    return {'level': level_num, 'side': 'short', 'price': lvl['upper']}
                if low <= lvl['lower']:
                    lvl['touched'] = True
                    return {'level': level_num, 'side': 'long', 'price': lvl['lower']}
        return None

    def should_reset(self, grid: Dict, bull_break: bool, bear_break: bool) -> bool:
        """그리드 재설정 조건"""
        any_touched = any(l['touched'] for l in grid['levels'].values())
        return self.reset_on_touch and any_touched and not (bull_break or bear_break)

    def reset_grid(self, grid: Dict, new_center: float, atr: float, tick_size: float) -> Dict:
        """그리드 재설정"""
        if self.recenter:
            grid['center'] = round(new_center / tick_size) * tick_size
        grid['levels'] = self.calculate_levels(grid['center'], atr, tick_size)['levels']
        return grid


# ============================================================
# 메인 트레이딩 엔진
# ============================================================

class OFSV3Engine:
    """OFSV3 메인 트레이딩 엔진"""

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
        self.equity = self.params.risk.get('initial_equity', 50000)
        self.daily_pnl = 0.0
        self.max_daily_loss = self.params.risk['max_daily_loss_pct'] * self.equity

        # 파라미터
        self.breakout_len = self.params.breakout['breakout_length']
        self.tp_mult = self.params.breakout['tp_atr_multiplier']
        self.sl_mult = self.params.breakout['sl_atr_multiplier']
        self.qty_per_order = self.params.breakout['qty_per_order']

        logger.info(f"OFSV3 Engine initialized for {symbol}")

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

        # 5. 그리드 관리
        if self.grid_state:
            orders.extend(self._manage_grid(md))

        return orders

    def _check_entry(self, md: MarketData) -> List[Order]:
        """진입 조건 체크"""
        orders = []

        range_high = getattr(md, 'range_high', md.high)
        range_low = getattr(md, 'range_low', md.low)

        # 돌파 방향 판단
        bull_break = md.close > range_high
        bear_break = md.close < range_low

        if not (bull_break or bear_break):
            return orders

        # 방향별 필터 체크
        if bull_break:
            if not self._check_filters_for_direction(md, 'long'):
                return orders
            orders.extend(self._enter_long(md, range_high))
        elif bear_break:
            if not self._check_filters_for_direction(md, 'short'):
                return orders
            orders.extend(self._enter_short(md, range_low))

        return orders

    def _check_filters_for_direction(self, md: MarketData, direction: str) -> bool:
        """방향별 필터 체크 (트렌드 필터 방향 고려)"""
        results = self.filters.check_all(md)

        # 트렌드 필터 방향 검증
        if self.filters.enabled_filters['trend']:
            adx_thresh = self.params.breakout['adx_threshold']
            if md.adx < adx_thresh:
                return False
            if direction == 'long' and md.ema_fast <= md.ema_slow:
                return False
            if direction == 'short' and md.ema_fast >= md.ema_slow:
                return False

        # 다른 필터들은 방향 무관
        active = {k: v for k, v in results.items() if v != FilterState.UNKNOWN and k != 'trend'}
        if not active:
            return True

        passed = {k for k, v in active.items() if v == FilterState.PASS}

        if self.filters.combination == "AND":
            return len(passed) == len(active)
        elif self.filters.combination == "OR":
            return len(passed) >= 1
        elif self.filters.combination == "WEIGHTED":
            total_weight = sum(self.filters.filter_weights.get(k, 1.0) for k in active)
            passed_weight = sum(self.filters.filter_weights.get(k, 1.0) for k in passed)
            required_weight = total_weight * (self.filters.min_filters / len(active))
            return passed_weight >= required_weight

        return True

    def _enter_long(self, md: MarketData, ref_price: float) -> List[Order]:
        """롱 진입"""
        orders = []

        # 기본 수량
        base_lot = self.lot_calc.calculate_base_lot(self.equity, auto_lot=True)
        size = self.qty_per_order * base_lot

        # 진입가 = 기준가 반올림
        entry_price = round(ref_price / self.tick_size) * self.tick_size

        # TP/SL 계산
        atr = md.atr if md.atr > 0 else (ref_price * 0.01)
        tp1 = round((entry_price + atr * self.tp_mult) / self.tick_size) * self.tick_size
        sl = round((entry_price - atr * self.sl_mult) / self.tick_size) * self.tick_size

        # 그리드 초기화
        self.grid_state = self.grid.calculate_levels(entry_price, atr, self.tick_size)

        # 포지션 생성
        self.position = Position(
            side='long',
            entry_price=entry_price,
            size=size,
            entry_time=md.timestamp,
            entry_id=f"BO_L_{md.timestamp.strftime('%H%M%S')}",
            avg_entry_price=entry_price,
            total_size=size,
            tp1_price=tp1,
            sl_price=sl,
            remaining_size=size
        )

        # 주문 생성
        orders.append(Order(
            side='buy',
            order_type='market',
            size=size,
            tag=self.position.entry_id,
            timestamp=md.timestamp
        ))

        # TP/SL 주문
        orders.append(Order(
            side='sell',
            order_type='limit',
            size=size * 0.5,  # 1차 익절 50%
            price=tp1,
            tag=f"{self.position.entry_id}_TP1",
            timestamp=md.timestamp
        ))
        orders.append(Order(
            side='sell',
            order_type='stop',
            size=size,
            stop_price=sl,
            tag=f"{self.position.entry_id}_SL",
            timestamp=md.timestamp
        ))

        logger.info(f"LONG ENTRY: {size} @ {entry_price}, TP1={tp1}, SL={sl}")
        return orders

    def _enter_short(self, md: MarketData, ref_price: float) -> List[Order]:
        """숏 진입"""
        orders = []

        base_lot = self.lot_calc.calculate_base_lot(self.equity, auto_lot=True)
        size = self.qty_per_order * base_lot

        entry_price = round(ref_price / self.tick_size) * self.tick_size

        atr = md.atr if md.atr > 0 else (ref_price * 0.01)
        tp1 = round((entry_price - atr * self.tp_mult) / self.tick_size) * self.tick_size
        sl = round((entry_price + atr * self.sl_mult) / self.tick_size) * self.tick_size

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
            sl_price=sl,
            remaining_size=size
        )

        orders.append(Order(
            side='sell',
            order_type='market',
            size=size,
            tag=self.position.entry_id,
            timestamp=md.timestamp
        ))
        orders.append(Order(
            side='buy',
            order_type='limit',
            size=size * 0.5,
            price=tp1,
            tag=f"{self.position.entry_id}_TP1",
            timestamp=md.timestamp
        ))
        orders.append(Order(
            side='buy',
            order_type='stop',
            size=size,
            stop_price=sl,
            tag=f"{self.position.entry_id}_SL",
            timestamp=md.timestamp
        ))

        logger.info(f"SHORT ENTRY: {size} @ {entry_price}, TP1={tp1}, SL={sl}")
        return orders

    def _manage_position(self, md: MarketData) -> List[Order]:
        """포지션 관리 (청산, 피라미딩)"""
        if not self.position:
            return []

        orders = []
        pos = self.position

        # 손절 체크
        if pos.side == 'long' and md.low <= pos.sl_price:
            orders.append(Order(
                side='sell', order_type='market', size=pos.remaining_size,
                tag=f"{pos.entry_id}_SL_HIT", timestamp=md.timestamp
            ))
            self._close_position(md, 'STOP_LOSS')
            return orders

        if pos.side == 'short' and md.high >= pos.sl_price:
            orders.append(Order(
                side='buy', order_type='market', size=pos.remaining_size,
                tag=f"{pos.entry_id}_SL_HIT", timestamp=md.timestamp
            ))
            self._close_position(md, 'STOP_LOSS')
            return orders

        # 1차 익절 체크
        if not pos.tp1_filled:
            if pos.side == 'long' and md.high >= pos.tp1_price:
                orders.append(Order(
                    side='sell', order_type='market', size=pos.total_size * 0.5,
                    tag=f"{pos.entry_id}_TP1_HIT", timestamp=md.timestamp
                ))
                pos.tp1_filled = True
                pos.remaining_size *= 0.5
                # SL을 진입가로 이동 (BE)
                pos.sl_price = pos.avg_entry_price
                logger.info(f"TP1 HIT: {pos.side} remaining={pos.remaining_size}")

        # 2차 익절 (VAL/VAH) - 그리드 레벨 기반
        # 실제로는 VP 레벨 도달 시

        # 난진/피라미딩 추가 진입 체크 (역행 시)
        # 이 부분은 그리드 터치와 연동

        return orders

    def _manage_grid(self, md: MarketData) -> List[Order]:
        """그리드 터치 관리"""
        if not self.grid_state or not self.position:
            return []

        orders = []

        # 터치 체크
        touch = self.grid.check_touch(self.grid_state, md.high, md.low)
        if touch:
            level = touch['level']
            side = touch['side']
            price = touch['price']

            logger.info(f"GRID TOUCH: level={level} side={side} @ {price}")

            # 역방향이면 추가 진입 (난진)
            if (self.position.side == 'long' and side == 'short') or \
               (self.position.side == 'short' and side == 'long'):

                if self.position.level < self.grid.levels:
                    # 피라미딩 추가
                    add_lot = self.lot_calc.calculate_level_lot(
                        self.lot_calc.calculate_base_lot(self.equity),
                        self.position.level + 1
                    )

                    # 평균 진입가 업데이트
                    old_total = self.position.avg_entry_price * self.position.total_size
                    new_total = old_total + price * add_lot
                    self.position.total_size += add_lot
                    self.position.avg_entry_price = new_total / self.position.total_size
                    self.position.level += 1

                    # 추가 주문
                    orders.append(Order(
                        side='sell' if self.position.side == 'long' else 'buy',
                        order_type='market',
                        size=add_lot,
                        tag=f"{self.position.entry_id}_NANZIN_L{self.position.level}",
                        timestamp=md.timestamp
                    ))

                    logger.info(f"NANZIN ADD: L{self.position.level} size={add_lot} @ {price}")

        # 그리드 재설정 체크 (돌파 없으면서 터치 발생 시)
        # 실제로는 bull_break/bear_break 상태 필요

        return orders

    def _close_position(self, md: MarketData, reason: str):
        """포지션 청산"""
        if not self.position:
            return

        pnl = 0
        exit_price = md.close
        if self.position.side == 'long':
            pnl = (exit_price - self.position.avg_entry_price) * self.position.total_size
            # 롱 청산 = 매도
            self.equity += exit_price * self.position.total_size
        else:
            pnl = (self.position.avg_entry_price - exit_price) * self.position.total_size
            # 숏 청산 = 매수
            self.equity -= exit_price * self.position.total_size

        # 수수료
        commission = self.params.backtest.get('commission_per_lot', 5.0) * self.position.total_size
        self.equity -= commission
        pnl -= commission

        self.daily_pnl += pnl
        self.trade_history.append({
            'entry_id': self.position.entry_id,
            'side': self.position.side,
            'entry_price': self.position.avg_entry_price,
            'exit_price': exit_price,
            'size': self.position.total_size,
            'entry_time': self.position.entry_time,
            'exit_time': md.timestamp,
            'pnl': pnl,
            'reason': reason
        })

        logger.info(f"POSITION CLOSED: {self.position.side} PnL={pnl:.2f} reason={reason} equity={self.equity:.2f}")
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
                'unrealized_pnl': 0  # 계산 필요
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
        # 데이터 준비
        df = self.engine.prepare_data(df)

        # 돌파 범위 미리 계산 (직전 봉부터 N개)
        df['range_high'] = df['high'].shift(1).rolling(self.breakout_len).max()
        df['range_low'] = df['low'].shift(1).rolling(self.breakout_len).min()

        equity_curve = []
        trades = []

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
                range_high=row.get('range_high', 0),
                range_low=row.get('range_low', 0)
            )

            current_equity = self.engine.equity
            orders = self.engine.on_bar(md, current_equity)

            # 주문 체결 시뮬레이션 (간이: 시장가 즉시 체결, 지정가/스톱은 고가/저가 터치 시)
            for order in orders:
                self._simulate_fill(order, md)

            equity_curve.append({
                'timestamp': md.timestamp,
                'equity': self.engine.equity,
                'daily_pnl': self.engine.daily_pnl
            })

        # 결과 정리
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
        """주문 체결 시뮬레이션 (간이)"""
        if order.order_type == 'market':
            fill_price = md.close
        elif order.order_type == 'limit':
            if order.side == 'buy' and md.low <= order.price:
                fill_price = order.price
            elif order.side == 'sell' and md.high >= order.price:
                fill_price = order.price
            else:
                return  # 미체결
        elif order.order_type == 'stop':
            if order.side == 'buy' and md.high >= order.stop_price:
                fill_price = order.stop_price
            elif order.side == 'sell' and md.low <= order.stop_price:
                fill_price = order.stop_price
            else:
                return  # 미체결
        else:
            return

        # 수수료/슬리피지 적용
        commission = self.params.backtest.get('commission_per_lot', 5.0) * order.size
        slippage = self.params.backtest.get('slippage_ticks', 1) * self.engine.tick_size * order.size

        # Equity 업데이트
        if order.side == 'buy':
            cost = fill_price * order.size + commission + slippage
            self.engine.equity -= cost
        else:
            cost = fill_price * order.size - commission - slippage
            self.engine.equity += cost

        logger.debug(f"FILL: {order.side} {order.size} @ {fill_price} ({order.tag}) equity={self.engine.equity:.2f}")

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

    params_path = "trading_rules_resolved.yaml"

    # 샘플 데이터 생성 (실제로는 CSV/DB에서 로드)
    dates = pd.date_range('2024-01-01', periods=1000, freq='5min')
    np.random.seed(42)
    close = 2000 + np.cumsum(np.random.randn(1000) * 2)

    sample_df = pd.DataFrame({
        'open': close + np.random.randn(1000) * 0.5,
        'high': close + np.abs(np.random.randn(1000)) * 2,
        'low': close - np.abs(np.random.randn(1000)) * 2,
        'close': close,
        'volume': np.random.randint(100, 1000, 1000)
    }, index=dates)

    # 백테스트 실행
    runner = BacktestRunner(params_path, "XAUUSD.s")
    results = runner.run(sample_df)

    print("\n=== BACKTEST RESULTS ===")
    print(f"Final Equity: ${results['final_equity']:,.2f}")
    print(f"Total Trades: {results['total_trades']}")
    print(f"Win Rate: {results['win_rate']*100:.1f}%")
    print(f"Total PnL: ${results['total_pnl']:,.2f}")
    print(f"Max Drawdown: {results['max_drawdown']*100:.2f}%")

    if len(results['trades']) > 0:
        print("\nRecent Trades:")
        print(results['trades'].tail(10)[['side', 'entry_price', 'exit_price', 'size', 'pnl', 'reason']].to_string())