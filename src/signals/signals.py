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
    atr_stop_multiple: float = 2.0        # 사전값: stop = close ∓ mult×ATR (고정 모드용)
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
    # --- 진입 모드 (Phase 8d, AS-09 확장) ---
    entry_mode: str = "breakout"               # "breakout" | "pullback"
    pullback_atr_mult: float = 0.5             # 풀백 허용 폭 (진입가 - brk_hi ≤ mult×ATR)
    pullback_max_bars: int = 8                 # 돌파 후 최대 대기 봉 수
    pullback_retest_confirm: bool = True       # 리테스트 확인: close > brk_hi 재상향
    # --- 동적 스탑 (Phase 8e, AS-09 확장) ---
    use_dynamic_stop: bool = False             # ADX 기반 레짐별 ATR 배수 사용
    adx_period: int = 14                       # ADX 계산 기간 (Wilder)
    adx_threshold: float = 25.0                # ADX ≥ threshold → 추세, 미만 → 횡보
    atr_stop_multiple_trend: float = 3.0       # 추세 레짐 스탑 배수
    atr_stop_multiple_range: float = 1.5       # 횡보 레짐 스탑 배수
    # --- 복합 레짐 (Phase 8f/8g, AS-09 확장) ---
    use_composite_regime: bool = False         # ADX 분류 → 레짐별 전용 진입/청산 로직
    # 추세 레짐 파라미터 (ADX ≥ 25) — Phase 8g 기본값
    trend_atr_stop_mult: float = 3.0           # 추세: 와이드 스탑
    trend_trailing_atr_mult: float = 1.8       # 추세: 트레일링 1.8 (Phase 8g: 2.0→1.8 타이트)
    trend_tp_r_multiples: tuple[tuple[float, float], ...] = ((1.8, 0.4),)  # R=1.8× 40% 익절 (8g: 2.0×50%→1.8×40%)
    trend_max_hold_bars: int = 150             # 추세: 최대 보유 150봉 (8g: 200→150)
    # 횡보 레짐 파라미터 (ADX < 25) — Phase 8g 기본값
    range_atr_stop_mult: float = 1.2           # 횡보: 타이트 스탑
    range_trailing_atr_mult: float | None = None  # 횡보: 트레일링 없음
    range_tp_r_multiples: tuple[tuple[float, float], ...] = ((1.0, 1.0),)  # R=1.0× 100% 익절
    range_max_hold_bars: int = 36              # 횡보: 최대 보유 36봉 (8g: 48→36, 9시간)
    # 볼린저밴드 + RSI (횡보 진입용) — Phase 8g 기본값
    bb_period: int = 20
    bb_mult: float = 2.0
    rsi_period: int = 14
    rsi_oversold: float = 25.0                 # 과매도 25 (8g: 30→25 더 극단적)
    rsi_overbought: float = 75.0               # 과매수 75 (8g: 70→75 더 극단적)
    # Phase 8g 신규 필터 (횡보 레짐 전용)
    range_bb_width_min_pct: float = 0.005      # BB 폭 ≥ 0.5% × close (좁은 밴드 차단)
    range_adx_max: float = 20.0                # ADX ≤ 20 (강한 횡보만 허용, 20~25 불확실 구간 제외)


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


def adx_at(bars: list[Candle], i: int, period: int) -> float | None:
    """Wilder smoothing ADX(period) — bars[i] 포함 직전 period 봉.

    ADX = 100 * smoothed(|DI+ - DI-| / (DI+ + DI-))
    DI+ = 100 * smoothed(+DM) / smoothed(TR)
    DI- = 100 * smoothed(-DM) / smoothed(TR)
    +DM = max(high - prev_high, 0) if > max(prev_low - low, 0) else 0
    -DM = max(prev_low - low, 0) if > max(high - prev_high, 0) else 0
    """
    if i < period * 2:  # 초기 스무딩용 추가 데이터 필요
        return None

    # 첫 period 봉으로 초기 TR, +DM, -DM 계산
    tr_sum = 0.0
    pdm_sum = 0.0
    mdm_sum = 0.0
    for j in range(i - period * 2 + 1, i - period + 2):
        c = bars[j]
        pc = bars[j - 1]
        tr = max(c.high - c.low, abs(c.high - pc.close), abs(c.low - pc.close))
        pdm = max(c.high - pc.high, 0.0)
        mdm = max(pc.low - c.low, 0.0)
        if pdm > mdm:
            mdm = 0.0
        else:
            pdm = 0.0
        tr_sum += tr
        pdm_sum += pdm
        mdm_sum += mdm

    # Wilder smoothing: smoothed = prev * (period-1)/period + current/period
    alpha = 1.0 / period
    tr_smooth = tr_sum / period
    pdm_smooth = pdm_sum / period
    mdm_smooth = mdm_sum / period

    dx_sum = 0.0
    dx_count = 0
    for j in range(i - period + 1, i + 1):
        c = bars[j]
        pc = bars[j - 1]
        tr = max(c.high - c.low, abs(c.high - pc.close), abs(c.low - pc.close))
        pdm = max(c.high - pc.high, 0.0)
        mdm = max(pc.low - c.low, 0.0)
        if pdm > mdm:
            mdm = 0.0
        else:
            pdm = 0.0

        tr_smooth = tr_smooth * (1 - alpha) + tr * alpha
        pdm_smooth = pdm_smooth * (1 - alpha) + pdm * alpha
        mdm_smooth = mdm_smooth * (1 - alpha) + mdm * alpha

        if tr_smooth > 0:
            di_plus = 100.0 * pdm_smooth / tr_smooth
            di_minus = 100.0 * mdm_smooth / tr_smooth
            di_sum = di_plus + di_minus
            if di_sum > 0:
                dx = 100.0 * abs(di_plus - di_minus) / di_sum
                dx_sum += dx
                dx_count += 1

    if dx_count == 0:
        return None
    return dx_sum / dx_count


def bollinger_bands(bars: list[Candle], i: int, period: int, mult: float) -> tuple[float, float, float] | None:
    """볼린저밴드 (SMA, 상단, 하단) — bars[i] 포함 직전 period 봉."""
    if i < period - 1:
        return None
    closes = [bars[j].close for j in range(i - period + 1, i + 1)]
    sma = sum(closes) / period
    variance = sum((c - sma) ** 2 for c in closes) / period
    std = variance ** 0.5
    upper = sma + mult * std
    lower = sma - mult * std
    return sma, upper, lower


def rsi_at(bars: list[Candle], i: int, period: int) -> float | None:
    """Wilder smoothing RSI(period) — bars[i] 포함 직전 period 봉."""
    if i < period:
        return None

    # 첫 period 봉으로 초기 gain/loss 계산
    gain_sum = 0.0
    loss_sum = 0.0
    for j in range(i - period + 1, i + 1):
        change = bars[j].close - bars[j - 1].close
        if change > 0:
            gain_sum += change
        else:
            loss_sum += -change

    avg_gain = gain_sum / period
    avg_loss = loss_sum / period

    # Wilder smoothing으로 현재 봉까지 업데이트
    alpha = 1.0 / period
    for j in range(i - period + 2, i + 1):
        change = bars[j].close - bars[j - 1].close
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        avg_gain = avg_gain * (1 - alpha) + gain * alpha
        avg_loss = avg_loss * (1 - alpha) + loss * alpha

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def make_strategy(cfg: SignalConfig):
    cache: dict[str, float] = {}   # H-04 문턥 1회 계산 캐시
    vol_regime_cache: dict[str, float] = {}  # 변동성 레짐 문턥 (세그먼트별 1회)
    # --- Phase 8d: 풀백 진입 상태 (캐시로 유지) ---
    # "pb_state": {"dir": +1/-1, "brk_level": float, "brk_bar_idx": int, "waiting": bool}
    # "pb_state" 없으면 대기 중 아님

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

        a = atr_at(bars, i, cfg.atr_period)
        if a is None or a <= 0:
            return []

        # --- Phase 8c: 변동성 레짐 필터 (진입 모드 공통) ---
        if cfg.use_vol_regime_filter:
            if "vol_thr" not in vol_regime_cache and i >= cfg.vol_regime_train_bars:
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
                    # 레짐 필터 차단 시 풀백 대기 상태도 리셋
                    cache.pop("pb_state", None)
                    return []

        # --- Phase 8c: 세션 필터 ---
        if cfg.use_session_filter:
            hour = cur.open_time.hour
            if not (cfg.session_start_hour <= hour < cfg.session_end_hour):
                cache.pop("pb_state", None)
                return []

        # --- Phase 8f: 복합 레짐 (ADX 분류 → 레짐별 전용 로직) ---
        if cfg.use_composite_regime:
            return _composite_regime_strategy(bars, i, n, brk_hi, brk_lo, cur, a, cfg, cache)

        # --- Phase 8d: 풀백 진입 로직 ---
        if cfg.entry_mode == "pullback":
            return _pullback_strategy(bars, i, n, brk_hi, brk_lo, cur, a, cfg, cache)

        # --- 기존 브레이크아웃 진입 (Phase 8/8b/8c 호환) ---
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

        if cfg.use_vol_block:
            if "thr" not in cache and i >= cfg.vol_block_train_bars:
                series = [atr_at(bars, j, cfg.atr_period) for j in range(cfg.atr_period, cfg.vol_block_train_bars)]
                series = [v for v in series if v is not None]
                if series:
                    cache["thr"] = _quantile(sorted(series), cfg.volatility_block_quantile)
            if "thr" in cache and a > cache["thr"]:
                return []

        # --- Phase 8e: 동적 스탑 (ADX 기반 레짐별 ATR 배수) ---
        if cfg.use_dynamic_stop:
            adx = adx_at(bars, i, cfg.adx_period)
            if adx is not None:
                # ADX ≥ threshold → 추세 레짐 (와이드 스탑), 미만 → 횡보 레짐 (타이트 스탑)
                if adx >= cfg.adx_threshold:
                    stop_mult = cfg.atr_stop_multiple_trend
                else:
                    stop_mult = cfg.atr_stop_multiple_range
            else:
                # ADX 계산 불가 시 고정값 폴백
                stop_mult = cfg.atr_stop_multiple
        else:
            stop_mult = cfg.atr_stop_multiple

        stop = cur.close - sig * stop_mult * a
        return [Intent(sig, stop=stop, tag=f"bo{n}",
                        trailing_atr_multiple=cfg.trailing_atr_multiple,
                        tp_r_multiples=cfg.tp_r_multiples,
                        max_hold_bars=cfg.max_hold_bars)]

    return strat


def _pullback_strategy(bars: list[Candle], i: int, n: int,
                        brk_hi: float, brk_lo: float, cur, a: float,
                        cfg: SignalConfig, cache: dict) -> list[Intent]:
    """풀백/리테스트 진입 로직.

    상태 머신:
    1. 대기 중 아님 → 돌파 발생 시 대기 상태로 진입 (brk_level, brk_bar_idx 저장)
    2. 대기 중 → 풀백 조건 확인 (low ≤ brk_hi + pullback_atr_mult×ATR)
       - 풀백 발생 → 리테스트 확인 (close > brk_hi) 시 진입
       - 최대 대기 봉 수 초과 → 대기 해제
    3. 진입 후 → 대기 상태 리셋
    """
    # 기존 필터 적용 (트렌드/볼륨/변동성차단)
    if cfg.use_trend:
        sma = sum(b.close for b in bars[i - cfg.trend_sma_period + 1:i + 1]) / cfg.trend_sma_period
    if cfg.use_volume:
        vma = sum(b.tick_volume for b in bars[i - cfg.volume_ma_period:i]) / cfg.volume_ma_period

    # 현재 봉의 돌파 신호 확인
    sig_long = cur.close > brk_hi
    sig_short = cur.close < brk_lo if cfg.allow_short else False

    # --- 상태: 풀백 대기 중인지 확인 ---
    pb = cache.get("pb_state")
    waiting = pb is not None and pb.get("waiting", False)

    if waiting:
        # 대기 중: 풀백 + 리테스트 조건 체크
        dir = pb["dir"]
        brk_level = pb["brk_level"]
        brk_idx = pb["brk_bar_idx"]
        bars_waited = i - brk_idx

        # 최대 대기 봉 수 초과 → 대기 해제
        if bars_waited > cfg.pullback_max_bars:
            cache.pop("pb_state", None)
            waiting = False
        else:
            # 풀백 확인: 가격이 돌파 레벨 근처로 되돌아왔는지
            pullback_dist = cfg.pullback_atr_mult * a
            if dir > 0:
                # 롱: low가 brk_hi - pullback_dist 이하로 내려왔는지
                pulled_back = cur.low <= brk_level + pullback_dist
                # 리테스트 확인: close가 brk_hi 위로 다시 올라왔는지
                retested = (not cfg.pullback_retest_confirm) or (cur.close > brk_level)
            else:
                # 숏: high가 brk_lo + pullback_dist 이상으로 올라갔는지
                pulled_back = cur.high >= brk_level - pullback_dist
                retested = (not cfg.pullback_retest_confirm) or (cur.close < brk_level)

            if pulled_back and retested:
                # 필터 체크
                if cfg.use_trend:
                    if (dir > 0 and cur.close < sma) or (dir < 0 and cur.close > sma):
                        cache.pop("pb_state", None)
                        return []
                if cfg.use_volume:
                    if vma > 0 and cur.tick_volume < cfg.volume_threshold_ratio * vma:
                        cache.pop("pb_state", None)
                        return []

                # --- Phase 8e: 동적 스탑 (풀백 진입에도 적용) ---
                if cfg.use_dynamic_stop:
                    adx = adx_at(bars, i, cfg.adx_period)
                    if adx is not None:
                        if adx >= cfg.adx_threshold:
                            stop_mult = cfg.atr_stop_multiple_trend
                        else:
                            stop_mult = cfg.atr_stop_multiple_range
                    else:
                        stop_mult = cfg.atr_stop_multiple
                else:
                    stop_mult = cfg.atr_stop_multiple

                # 진입 확정
                stop = cur.close - dir * stop_mult * a
                cache.pop("pb_state", None)
                return [Intent(dir, stop=stop, tag=f"pb{n}",
                                trailing_atr_multiple=cfg.trailing_atr_multiple,
                                tp_r_multiples=cfg.tp_r_multiples,
                                max_hold_bars=cfg.max_hold_bars)]

    # --- 대기 중 아님: 새 돌파 발생 시 대기 시작 ---
    if not waiting:
        if sig_long:
            # 롱 돌파 발생 → 대기 상태 등록
            cache["pb_state"] = {"dir": 1, "brk_level": brk_hi, "brk_bar_idx": i, "waiting": True}
        elif sig_short:
            # 숏 돌파 발생 → 대기 상태 등록
            cache["pb_state"] = {"dir": -1, "brk_level": brk_lo, "brk_bar_idx": i, "waiting": True}

    return []


def _composite_regime_strategy(bars: list[Candle], i: int, n: int,
                                brk_hi: float, brk_lo: float, cur, a: float,
                                cfg: SignalConfig, cache: dict) -> list[Intent]:
    """Phase 8f/8g: 복합 레짐 — ADX 분류 후 레짐별 전용 진입/청산 로직.

    레짐 분류 (불변: ADX ≥ 25 추세, < 25 횡보):
    - ADX ≥ 25 (추세): 브레이크아웃 진입 + ATR 3.0× 스탑 + 트레일링 1.8× + R=1.8×40% 익절 + 최대 150봉
    - ADX < 25 (횡보): 볼린저밴드+RSI 평균회귀 진입 + ATR 1.2× 스탑 + 트레일링 없음 + R=1.0×100% 익절 + 최대 36봉
      + Phase 8g 강화: BB 폭 ≥ 0.5% × close, RSI 25/75, ADX ≤ 20 추가 필터
    """
    # ADX로 현재 레짐 판단
    adx = adx_at(bars, i, cfg.adx_period)
    if adx is None:
        return []  # ADX 계산 불가 시 진입 안 함

    is_trend = adx >= cfg.adx_threshold

    # --- 추세 레짐: 브레이크아웃 추종 (Phase 8g 미세조정) ---
    if is_trend:
        # 브레이크아웃 신호
        sig = 1 if cur.close > brk_hi else (-1 if cur.close < brk_lo else 0)
        if sig == 0 or (sig < 0 and not cfg.allow_short):
            return []

        # 추세 레짐 전용 파라미터 (SignalConfig 기본값 = Phase 8g 값)
        stop_mult = cfg.trend_atr_stop_mult
        trailing_mult = cfg.trend_trailing_atr_mult
        tp_r = cfg.trend_tp_r_multiples
        max_hold = cfg.trend_max_hold_bars
        tag = f"bo_trend{n}"

    # --- 횡보 레짐: 볼린저밴드 + RSI 평균회귀 (Phase 8g 필터 강화) ---
    else:
        # Phase 8g: ADX ≤ 20 추가 확인 (강한 횡보만)
        if adx > cfg.range_adx_max:
            return []

        # BB + RSI 계산
        bb = bollinger_bands(bars, i, cfg.bb_period, cfg.bb_mult)
        rsi = rsi_at(bars, i, cfg.rsi_period)
        if bb is None or rsi is None:
            return []
        _, bb_upper, bb_lower = bb

        # Phase 8g: BB 폭 필터 (좁은 밴드 = 저변동 구간 진입 차단)
        bb_width = (bb_upper - bb_lower) / cur.close
        if bb_width < cfg.range_bb_width_min_pct:
            return []

        # 롱: BB 하단 터치 + RSI 과매도 (SignalConfig 기본값 = Phase 8g: 25.0)
        sig_long = (cur.close <= bb_lower) and (rsi <= cfg.rsi_oversold)
        # 숏: BB 상단 터치 + RSI 과매수 (SignalConfig 기본값 = Phase 8g: 75.0)
        sig_short = (cur.close >= bb_upper) and (rsi >= cfg.rsi_overbought) and cfg.allow_short

        if sig_long:
            sig = 1
        elif sig_short:
            sig = -1
        else:
            return []

        # 횡보 레짐 전용 파라미터 (SignalConfig 기본값 = Phase 8g 값)
        stop_mult = cfg.range_atr_stop_mult
        trailing_mult = cfg.range_trailing_atr_mult
        tp_r = cfg.range_tp_r_multiples
        max_hold = cfg.range_max_hold_bars
        tag = f"bb_range{n}"

    # 공통: 스탑 계산 및 인텐트 반환
    stop = cur.close - sig * stop_mult * a
    return [Intent(sig, stop=stop, tag=tag,
                    trailing_atr_multiple=trailing_mult,
                    tp_r_multiples=tp_r,
                    max_hold_bars=max_hold)]
