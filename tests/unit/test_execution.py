"""Phase 5 체결/비용 모델 단위 테스트 — GOLD 실측 meta(point 0.01, contract 100,
swap −69.5/+15.07 POINTS, E-025/F-010 출처)로 손익·스왑·마진 손계산 검증 (TESTED)."""

import pytest

from execution.execution import CostModel

GOLD = CostModel(point=0.01, contract_size=100.0, swap_long=-69.5, swap_short=15.07)


# ---------------------------------------------------------------- 체결가

def test_long_entry_fills_at_ask_exit_at_bid():
    # bid 4380.64 + spread 30p(0.30) → 매수 4380.94 / 청산은 bid 그대로
    assert GOLD.fill_price("entry", +1, 4380.64, 30) == pytest.approx(4380.94)
    assert GOLD.fill_price("exit", +1, 4400.00, 30) == pytest.approx(4400.00)
    pnl = GOLD.realized(+1, 1.0, 4380.94, 4400.00)
    assert pnl == pytest.approx(1906.0)  # 19.06 × 100 oz


def test_short_entry_fills_at_bid_exit_at_ask():
    e = GOLD.fill_price("entry", -1, 4380.64, 30)
    x = GOLD.fill_price("exit", -1, 4400.00, 30)
    assert e == pytest.approx(4380.64)
    assert x == pytest.approx(4400.30)
    assert GOLD.realized(-1, 1.0, e, x) == pytest.approx(-1966.0)


def test_slippage_is_adverse_both_directions():
    c = CostModel(point=0.01, contract_size=100.0, slippage_points=5.0)
    assert c.fill_price("entry", +1, 100.0, 10) == pytest.approx(100.15)  # 100+0.10+0.05
    assert c.fill_price("exit", +1, 100.0, 10) == pytest.approx(99.95)    # 100-0.05


def test_cost_multiplier_doubles_spread_and_slippage():
    c = CostModel(point=0.01, contract_size=100.0, slippage_points=5.0, cost_multiplier=2.0)
    assert c.fill_price("entry", +1, 100.0, 30) == pytest.approx(100.70)  # 0.60+0.10


def test_mid_basis_splits_spread_around_mid():
    c = CostModel(point=0.01, contract_size=100.0, price_basis="mid")
    assert c.fill_price("entry", +1, 100.0, 30) == pytest.approx(100.15)  # mid+0.15
    assert c.fill_price("exit", +1, 100.0, 30) == pytest.approx(99.85)


# ---------------------------------------------------------------- 손익/스왑

def test_unrealized_is_liquidation_basis():
    # 롱: 진입 4380.94, 현재 bid 4400 → 지금 청산하면 4400에 팔므로 +1906
    assert GOLD.unrealized(+1, 1.0, 4380.94, 4400.0, 30) == pytest.approx(1906.0)
    # 숏: 진입 4380.64, 현재 bid 4400 → 사야 하므로 4400.30 → −1966
    assert GOLD.unrealized(-1, 1.0, 4380.64, 4400.0, 30) == pytest.approx(-1966.0)


def test_swap_points_mode_money_per_lot_day():
    # −69.5 points × 0.01 × 100 = −69.5 USD/lot/day (OBSERVED meta)
    assert GOLD.swap_per_lot_day(+1) == pytest.approx(-69.5)
    assert GOLD.swap_per_lot_day(-1) == pytest.approx(15.07)
    c2 = CostModel(point=0.01, contract_size=100.0, swap_long=-69.5, cost_multiplier=2.0)
    assert c2.swap_per_lot_day(+1) == pytest.approx(-139.0)


def test_commission_scales_with_multiplier():
    c = CostModel(commission_per_lot=7.0, cost_multiplier=2.0)
    assert c.commission(0.5) == pytest.approx(7.0)


# ---------------------------------------------------------------- 마진

def test_margin_required_and_leverage_unknown():
    assert GOLD.margin_required(4000.0, 1.0, 500) == pytest.approx(800.0)  # 4000×100/500
    assert GOLD.margin_required(4000.0, 1.0, None) is None  # leverage 미확보 → 체크 생략


def test_from_meta_uses_observed_values():
    meta = {"point": 0.01, "contract_size": 100.0, "swap_long": -69.5,
            "swap_short": 15.07, "swap_mode": "POINTS"}
    c = CostModel.from_meta(meta, commission_per_lot=0.0)
    assert c.point == 0.01 and c.contract_size == 100.0 and c.swap_short == 15.07
