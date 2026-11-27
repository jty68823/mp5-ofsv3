"""Phase 5 사이징·한도 단위 테스트 (TESTED)."""

import pytest

from risk.risk import LimitConfig, LimitEnforcer, SizingConfig, size_lots

CFG = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                   volume_step=0.01, volume_min=0.01, volume_max=100.0)


# ---------------------------------------------------------------- 사이징

def test_fixed_fractional_sizing_exact():
    # equity 10,000 × 0.25% = 25 / (5.00 × 100) = 0.05 lots
    lots, why = size_lots(10_000.0, 4380.94, 4375.94, 100.0, CFG)
    assert why == "ok" and lots == pytest.approx(0.05)


def test_sizing_rounds_down_to_step():
    # 25 / (1.10 × 100) = 0.2272… → step 0.01 아래로 → 0.22
    lots, _ = size_lots(10_000.0, 100.10, 99.00, 100.0, CFG)
    assert lots == pytest.approx(0.22)


def test_no_stop_is_rejected():
    lots, why = size_lots(10_000.0, 100.0, None, 100.0, CFG)
    assert lots is None and why == "stop_required_for_risk_sizing"


def test_below_volume_min_is_rejected():
    lots, why = size_lots(100.0, 100.0, 95.0, 100.0, CFG)  # 0.25/(500)=0.0005
    assert lots is None and why == "below_volume_min"


def test_compounding_off_uses_initial_balance():
    cfg = SizingConfig(risk_per_trade_pct=0.25, compounding=False, initial_balance=100_000.0)
    lots, _ = size_lots(1_000.0, 4380.94, 4375.94, 100.0, cfg)  # equity 무관, 초기 100k 기준
    assert lots == pytest.approx(0.5)


def test_martingale_is_structurally_impossible():
    # equity가 줄면 랏도 줄어든다 — 손실 후 증액이 사이징 구조상 불가
    big, _ = size_lots(10_000.0, 100.0, 95.0, 100.0, CFG)
    small, _ = size_lots(5_000.0, 100.0, 95.0, 100.0, CFG)
    assert small < big


def test_volume_max_clamp():
    cfg = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                       volume_step=0.01, volume_min=0.01, volume_max=0.03)
    lots, _ = size_lots(10_000.0, 4380.94, 4375.94, 100.0, cfg)
    assert lots == pytest.approx(0.03)


# ---------------------------------------------------------------- 한도

LIM = LimitConfig(max_daily_loss_pct=1.0, max_equity_drawdown_pct=5.0, max_open_positions=3)


def test_mdd_halts_strategy():
    e = LimitEnforcer(LIM)
    e.on_new_day(1, 1000.0)
    e.on_mark(1000.0, 1000.0)
    e.on_mark(949.0, 949.0)  # −5.1% ≥ 5%
    assert e.halted
    ok, why = e.can_open(0, 0.0, 0.1)
    assert not ok and why == "halted_mdd"
    assert any("MDD" in ev for ev in e.events)


def test_daily_loss_blocks_new_entries_only_that_day():
    e = LimitEnforcer(LIM)
    e.on_new_day(1, 1000.0)
    e.on_mark(990.0, 989.0)  # 실현 −1.1%
    ok, why = e.can_open(0, 0.0, 0.1)
    assert not ok and why == "daily_loss_block"
    e.on_new_day(2, 989.0)   # 새 날 → 해제
    assert e.can_open(0, 0.0, 0.1)[0]


def test_max_open_positions_and_gross_lots():
    e = LimitEnforcer(LimitConfig(max_daily_loss_pct=1.0, max_equity_drawdown_pct=5.0,
                                  max_open_positions=2, max_gross_lots=1.0))
    assert e.can_open(2, 0.5, 0.1) == (False, "max_open_positions")
    assert e.can_open(1, 0.9, 0.2) == (False, "max_gross_lots")
    assert e.can_open(1, 0.5, 0.4)[0]
