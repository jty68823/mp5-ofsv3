"""Phase 5 신호 모듈 단위 테스트 — H-01~H-04 메커니즘 검증 (TESTED)."""

from datetime import datetime, timedelta

from dataclasses import replace

from data.pipeline import Candle
from signals.signals import SignalConfig, atr_at, make_strategy

T0 = datetime(2026, 1, 19, 8, 0)
CFG = SignalConfig(breakout_lookback_bars=5, trend_sma_period=10, volume_ma_period=5,
                   atr_period=3, atr_stop_multiple=2.0, vol_block_train_bars=10_000)


def flat(n: int, price: float = 100.0, hl: float = 0.5, vol: int = 100, start: int = 0) -> list[Candle]:
    return [Candle(T0 + timedelta(minutes=15 * (start + i)), price, price + hl,
                   price - hl, price, vol, 10.0) for i in range(n)]


class Snap:
    def __init__(self, k): self.bars_seen = k


def test_breakout_long_with_atr_stop():
    bars = flat(11) + [Candle(T0 + timedelta(minutes=15 * 11), 100.5, 101.2, 100.4, 101.0, 200, 10.0)]
    intents = make_strategy(CFG)(bars, Snap(len(bars)))
    assert len(intents) == 1 and intents[0].direction == 1
    # stop = close − 2×ATR(3); ATR = (1.0+1.0+1.2)/3
    assert intents[0].stop == 101.0 - 2.0 * atr_at(bars, 11, 3)


def test_no_signal_inside_range():
    bars = flat(12)
    assert make_strategy(CFG)(bars, Snap(len(bars))) == []


def test_trend_filter_blocks_counter_trend():
    # 급락 후 횡보(90): 직전 5봉 high 90.5 돌파(91.5)이지만 SMA(10)=94.55 아래 → 차단
    bars = [Candle(T0 + timedelta(minutes=15 * i), 110 - 2 * i, 110.5 - 2 * i, 109.5 - 2 * i,
                   110 - 2 * i, 100, 10.0) for i in range(7)]
    bars += flat(5, price=90.0, start=7)
    bars.append(Candle(T0 + timedelta(minutes=15 * 12), 90.0, 92.3, 89.5, 91.5, 300, 10.0))
    assert make_strategy(CFG)(bars, Snap(len(bars))) == []
    # 필터 off면 동일 데이터에서 신호 발생 → 차단 사유가 trend임을 격리 증명
    assert len(make_strategy(replace(CFG, use_trend=False))(bars, Snap(len(bars)))) == 1


def test_volume_filter_blocks_thin_breakout():
    bars = flat(11, vol=100) + [Candle(T0 + timedelta(minutes=15 * 11), 100.5, 101.2, 100.4, 101.0, 10, 10.0)]
    assert make_strategy(CFG)(bars, Snap(len(bars))) == []  # vol 10 < MA 100
    # 동일 구조에서 거래량만 키우면 신호 발생 → 사유 격리
    bars2 = flat(11, vol=100) + [Candle(T0 + timedelta(minutes=15 * 11), 100.5, 101.2, 100.4, 101.0, 300, 10.0)]
    assert len(make_strategy(CFG)(bars2, Snap(len(bars2)))) == 1


def test_vol_block_uses_train_window_only():
    cfg = replace(CFG, vol_block_train_bars=12, volatility_block_quantile=0.5)
    bars = flat(12)  # 훈련 창 ATR = 1.0 → 문턱 1.0
    bars += [Candle(T0 + timedelta(minutes=15 * 12), 100.5, 105.0, 100.4, 104.0, 300, 10.0)]  # ATR 2.33 > 문턱
    assert make_strategy(cfg)(bars, Snap(len(bars))) == []
    # 필터 off면 통과 → 차단 사유 격리
    assert len(make_strategy(replace(cfg, use_vol_block=False))(bars, Snap(len(bars)))) == 1


def test_atr_simple_mean():
    bars = flat(5, hl=0.5)
    assert atr_at(bars, 4, 3) == 1.0  # TR = high−low = 1.0
