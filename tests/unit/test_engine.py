"""Phase 5 엔진 단위 테스트 — known-scenario 손익/스왑/마진 + look-ahead 정책 검증 (TESTED).

정책 재확인 (research/backtest_assumptions.md):
- close 신호 → **다음 봉 open** 체결 (같은 봉 체결 없음)
- 스탑은 bar H/L로 봉 내 체결, 갭이면 open
- strategy는 candles[:i+1]만 본다
"""

from datetime import datetime, timedelta

import pytest

from backtest.engine import Backtester, Intent, Snapshot
from data.pipeline import Candle
from execution.execution import CostModel
from risk.risk import LimitConfig, SizingConfig

T0 = datetime(2026, 1, 19, 8, 0)


def mk(i: int, o: float, h: float, l: float, c: float, spread: float = 10.0,
       day_offset: int = 0) -> Candle:
    return Candle(T0 + timedelta(minutes=15 * i, days=day_offset), o, h, l, c, 100, spread)


SIZ = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                   volume_step=0.01, volume_min=0.01, volume_max=100.0)
LIM = LimitConfig(max_daily_loss_pct=100.0, max_equity_drawdown_pct=100.0, max_open_positions=3)
COST = CostModel(point=0.01, contract_size=100.0)  # spread는 봉 avg_spread에서 (10p = 0.10)


def one_shot(direction: int, stop: float):
    def strat(bars: list[Candle], snap: Snapshot) -> list[Intent]:
        return [Intent(direction, stop=stop, tag="t")] if snap.bars_seen == 1 else []
    return strat


# ---------------------------------------------------------------- known scenario

def test_single_long_stopout_exact_pnl():
    bars = [mk(0, 100, 100, 100, 100), mk(1, 100, 100, 98, 98), mk(2, 98, 98, 98, 98)]
    res = Backtester(COST, SIZ, LIM, 10_000.0).run(bars, one_shot(+1, 99.0))
    assert len(res.trades) == 1
    t = res.trades[0]
    # b0 close 신호 → b1 open 체결: 100 + 0.10 = 100.10
    assert t.entry_time == bars[1].open_time          # 같은 봉 체결 없음
    assert t.entry_fill == pytest.approx(100.10)
    # 사이징: 25 / (1.10 × 100) = 0.227 → 0.22 lots
    assert t.lots == pytest.approx(0.22)
    # 스탑: b1 low 98 ≤ 99 → fill min(99, open 100) = 99
    assert t.exit_fill == pytest.approx(99.0) and t.exit_reason == "stop"
    assert t.net == pytest.approx((99.0 - 100.10) * 100 * 0.22)  # −24.2
    assert res.final_balance == pytest.approx(10_000.0 - 24.2)
    assert len(res.marks) == len(bars)


def test_gap_through_stop_fills_at_open():
    bars = [mk(0, 100, 100, 100, 100), mk(1, 97, 97, 97, 97)]  # 갭 하락: open 97 < stop 99
    res = Backtester(COST, SIZ, LIM, 10_000.0).run(bars, one_shot(+1, 99.0))
    t = res.trades[0]
    assert t.exit_fill == pytest.approx(97.0)  # stop이 아닌 open으로 체결


def test_no_lookahead_strategy_sees_only_confirmed_bars():
    bars = [mk(i, 100, 100, 100, 100) for i in range(5)]
    seen: list[tuple[int, datetime]] = []

    def strat(b, snap):
        seen.append((len(b), b[-1].open_time))
        return []

    Backtester(COST, SIZ, LIM, 10_000.0).run(bars, strat)
    assert [n for n, _ in seen] == [1, 2, 3, 4, 5]          # 호출 i에서 i+1개만
    assert [t for _, t in seen] == [b.open_time for b in bars]  # 마지막 봉 = 현재 확정 봉


# ---------------------------------------------------------------- 스왑/수수료/마진

def test_swap_applied_on_server_day_change():
    # 01-19 23:45 신호 → 01-20 00:00 진입 → 01-21 00:00 일 변경에 스왑 1회
    bars = [mk(0, 100, 100, 100, 100, day_offset=0),
            mk(92, 100, 100, 100, 100, day_offset=0),   # 01-20 00:00 (T0+23h)
            mk(188, 100, 100, 100, 100, day_offset=1),  # 01-21 00:00
            ]
    cost = CostModel(point=0.01, contract_size=100.0, swap_long=-69.5)
    res = Backtester(cost, SIZ, LIM, 10_000.0).run(bars, one_shot(+1, 95.0))
    assert len(res.trades) == 1
    t = res.trades[0]
    assert t.lots == pytest.approx(0.04)  # 25/(5.10×100)=0.049 → 0.04
    assert t.swap_total == pytest.approx(-69.5 * 0.04)  # −2.78
    assert t.exit_reason == "end_of_data"


def test_commission_charged_at_entry_and_in_net():
    bars = [mk(0, 100, 100, 100, 100), mk(1, 100, 100, 98, 98)]
    cost = CostModel(point=0.01, contract_size=100.0, commission_per_lot=7.0)
    res = Backtester(cost, SIZ, LIM, 10_000.0).run(bars, one_shot(+1, 99.0))
    t = res.trades[0]
    assert t.commission == pytest.approx(7.0 * 0.22)
    assert res.final_balance == pytest.approx(10_000.0 - 24.2 - 7.0 * 0.22)


def test_margin_check_rejects_when_insufficient():
    bars = [mk(0, 100, 100, 100, 100), mk(1, 100, 100, 100, 100)]
    big = SizingConfig(risk_per_trade_pct=100.0, compounding=True, initial_balance=10_000.0,
                       volume_step=0.1, volume_min=0.1, volume_max=1000.0)
    # lots ≈ 90.9 → margin = 100.10×100×90.9/50 ≈ 18,199 > 10,000
    res = Backtester(COST, big, LIM, 10_000.0, leverage=50).run(bars, one_shot(+1, 99.0))
    assert res.trades == []
    assert any("마진부족" in e for e in res.events)


# ---------------------------------------------------------------- 한도 (엔진 배합)

def test_daily_loss_block_stops_new_entries():
    bars = [mk(i, 100, 100, 98 if i % 2 else 100, 100) for i in range(6)]
    lim = LimitConfig(max_daily_loss_pct=0.2, max_equity_drawdown_pct=100.0, max_open_positions=3)

    def always(b, snap):
        return [Intent(+1, stop=99.0, tag="t")]

    res = Backtester(COST, SIZ, lim, 10_000.0).run(bars, always)
    assert len(res.trades) == 1  # 첫 손실(−0.242%) 후 당일 차단
    assert any("daily_loss_block" in e for e in res.events)


def test_mdd_halts_entirely():
    bars = [mk(i, 100, 100, 98 if i % 2 else 100, 100) for i in range(6)]
    lim = LimitConfig(max_daily_loss_pct=100.0, max_equity_drawdown_pct=0.1, max_open_positions=3)

    def always(b, snap):
        return [Intent(+1, stop=99.0, tag="t")]

    res = Backtester(COST, SIZ, lim, 10_000.0).run(bars, always)
    assert len(res.trades) == 1
    assert any(e.startswith("MDD") for e in res.events)


# ---------------------------------------------------------------- NETTING 반대 전환

def test_netting_reversal_closes_then_opens():
    bars = [mk(i, 100, 100, 100, 100) for i in range(3)]

    def flip(b, snap):
        if snap.bars_seen == 1:
            return [Intent(+1, stop=95.0, tag="L")]
        if snap.bars_seen == 2:
            return [Intent(-1, stop=105.0, tag="S")]
        return []

    res = Backtester(COST, SIZ, LIM, 10_000.0).run(bars, flip)
    assert len(res.trades) == 2
    assert res.trades[0].exit_reason == "signal"   # 롱이 signal로 청산
    assert res.trades[1].direction == -1


# ---------------------------------------------------------------- 비용 0 vs 비용 포함 (완료기준)

def test_cost_zero_vs_cost_included_side_by_side():
    ohlc = [(100, 101, 100, 101), (101, 105, 101, 104), (104, 104, 100, 100)]
    zero = [mk(i, *o, spread=0.0) for i, o in enumerate(ohlc)]
    full = [mk(i, *o, spread=30.0) for i, o in enumerate(ohlc)]
    cost_full = CostModel(point=0.01, contract_size=100.0, swap_long=-69.5,
                          swap_short=15.07, commission_per_lot=7.0, slippage_points=5.0)

    def breakout(b, snap):  # 단순: 첫 봉 롱, stop 3.0 아래
        return [Intent(+1, stop=b[-1].close - 3.0, tag="bo")] if snap.bars_seen == 1 else []

    r0 = Backtester(CostModel(point=0.01, contract_size=100.0), SIZ, LIM, 10_000.0).run(zero, breakout)
    r1 = Backtester(cost_full, SIZ, LIM, 10_000.0).run(full, breakout)
    net0, net1 = sum(t.net for t in r0.trades), sum(t.net for t in r1.trades)
    assert net1 < net0  # 비용 포함이 항상 불리 — 나란히 보고 가능해야 함
