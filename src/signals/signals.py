"""Phase 5 — 가설 신호 모듈 (src/signals 단일 모듈, 설계 D1).

H-01 breakout(lookback 10/20/40) · H-02 trend SMA · H-03 volume 확인 · H-04 변동성 차단.
모든 파라미터는 **사전(a priori) 연구값**(config hypotheses, AS-09)이며 OFSV3 실제 설정이 아니다.
H-05(news)는 캘린더 소스 미확보 — 메커니즘만 예약, 기본 off.

look-ahead 금지: 신호는 확정 봉(close된 봉)까지만 사용한다.
- breakout: **직전 N봉**의 high/low 범위(현재 봉 제외) 돌파
- volume: 현재 봉 거래량 ≥ 비율 × 직전 vol_ma봉 평균
- H-04 차단 문턱: **훈련 창(첫 train_bars봉)의 ATR 분포**로 1회 계산 후 고정 — 미래 참조 없음
"""

from __future__ import annotations

from dataclasses import dataclass

from backtest.engine import Intent, Snapshot
from data.pipeline import Candle


@dataclass(frozen=True)
class SignalConfig:
    breakout_lookback_bars: int = 20      # H-01
    trend_sma_period: int = 200           # H-02
    volume_ma_period: int = 20            # H-03
    volume_threshold_ratio: float = 1.0   # H-03
    atr_period: int = 14                  # H-04 + 스탑 거리
    atr_stop_multiple: float = 2.0        # 사전값: stop = close ∓ mult×ATR
    volatility_block_quantile: float = 0.95   # H-04
    vol_block_train_bars: int = 4 * 96    # 훈련 창 ≈ 첫 4거래일(96 M15봉/일) — AS-09 사전값
    use_trend: bool = True
    use_volume: bool = True
    use_vol_block: bool = True
    allow_short: bool = True
    # --- 청산 구조 (Phase 8b, AS-09 확장) ---
    trailing_atr_multiple: float | None = None     # 트레일링 거리 (ATR 배수, 예: 1.5)
    tp_r_multiples: tuple[tuple[float, float], ...] = ()  # ((R배수, 청산비율), ...)
    max_hold_bars: int | None = None               # 최대 보유 봉 수
    # --- 레짐/세션 필터 (Phase 8c, AS-09 확장) ---
    use_session_filter: bool = False           # H-09 세션 창
    session_start_hour: int = 9                # 서버시간 naive (F-006 slide: 09:00~23:00)
    session_end_hour: int = 23                 # 서버시간 naive
    use_vol_regime_filter: bool = False        # 변동성 레짐 필터
    vol_regime_quantile: float = 0.50          # 하위 분위 미만 차단 (0.5 = 상위 50%만 허용)
    vol_regime_train_bars: int = 384           # 세그먼트 직전 384봉만 사용 (Phase 8/8b와 동일)


def _tr(c: Candle, prev_close: float) -> float:
    return max(c.high - c.low, abs(c.high - prev_close), abs(c.low - prev_close))


def atr_at(bars: list[Candle], i: int, period: int) -> float | None:
    """간단 평균 ATR(period) — bars[i] 포함 직전 period 봉. TESTED."""
    if i < period:
        return None
    trs = [_tr(bars[j], bars[j - 1].close) for j in range(i - period + 1, i + 1)]
    return sum(trs) / period


def _quantile(sorted_vals: list[float], q: float) -> float:
    idx = min(len(sorted_vals) - 1, int(q * (len(sorted_vals) - 1)))
    return sorted_vals[idx]


def make_strategy(cfg: SignalConfig):
    cache: dict[str, float] = {}   # H-04 문턱 1회 계산 캐시
    vol_regime_cache: dict[str, float] = {}  # 변동성 레짐 문턥 (세그먼트별 1회)

    def strat(bars: list[Candle], snap: Snapshot) -> list[Intent]:
        i = len(bars) - 1
        n = cfg.breakout_lookback_bars
        warm = max(n, cfg.trend_sma_period if cfg.use_trend else 0,
                   cfg.volume_ma_period, cfg.atr_period) + 1
        if i < warm:
            return []

        cur = bars[i]
        brk_hi = max(b.high for b in bars[i - n:i])       # 직전 N봉 (현재 봉 제외)
        brk_lo = min(b.low for b in bars[i - n:i])
        sig = 1 if cur.close > brk_hi else (-1 if cur.close < brk_lo else 0)
        if sig == 0 or (sig < 0 and not cfg.allow_short):
            return []

        if cfg.use_trend:
            sma = sum(b.close for b in bars[i - cfg.trend_sma_period + 1:i + 1]) / cfg.trend_sma_period
            if (sig > 0 and cur.close < sma) or (sig < 0 and cur.close > sma):
                return []

        if cfg.use_volume:
            vma = sum(b.tick_volume for b in bars[i - cfg.volume_ma_period:i]) / cfg.volume_ma_period
            if vma > 0 and cur.tick_volume < cfg.volume_threshold_ratio * vma:
                return []

        a = atr_at(bars, i, cfg.atr_period)
        if a is None or a <= 0:
            return []

        if cfg.use_vol_block:
            if "thr" not in cache and i >= cfg.vol_block_train_bars:
                # 훈련 창 ATR 분포만 — 이 시점 이후 고정, 미래 재계산 없음
                series = [atr_at(bars, j, cfg.atr_period) for j in range(cfg.atr_period, cfg.vol_block_train_bars)]
                series = [v for v in series if v is not None]
                if series:
                    cache["thr"] = _quantile(sorted(series), cfg.volatility_block_quantile)
            if "thr" in cache and a > cache["thr"]:
                return []

        # --- Phase 8c: 세션 필터 (서버시간 naive) ---
        if cfg.use_session_filter:
            hour = cur.open_time.hour
            if not (cfg.session_start_hour <= hour < cfg.session_end_hour):
                return []

        # --- Phase 8c: 변동성 레짐 필터 ---
        if cfg.use_vol_regime_filter:
            if "vol_thr" not in vol_regime_cache and i >= cfg.vol_regime_train_bars:
                # 세그먼트 직전 384봉 ATR/close 분포로 1회 계산
                series = []
                for j in range(cfg.atr_period, cfg.vol_regime_train_bars):
                    atr = atr_at(bars, j, cfg.atr_period)
                    if atr is not None and atr > 0:
                        series.append(atr / bars[j].close)
                if series:
                    vol_regime_cache["vol_thr"] = _quantile(sorted(series), cfg.vol_regime_quantile)
            if "vol_thr" in vol_regime_cache:
                cur_vol = a / cur.close
                if cur_vol < vol_regime_cache["vol_thr"]:
                    return []

        stop = cur.close - sig * cfg.atr_stop_multiple * a
        return [Intent(sig, stop=stop, tag=f"bo{n}",
                        trailing_atr_multiple=cfg.trailing_atr_multiple,
                        tp_r_multiples=cfg.tp_r_multiples,
                        max_hold_bars=cfg.max_hold_bars)]

    return strat
