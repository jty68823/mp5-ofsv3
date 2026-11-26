"""src/analytics/performance.py 단위 테스트.

plan §2.3의 CLAIMED 숫자를 fixture로 사용해 감사 계산이 plan의 서술
(약 9.30배/+830.4%, 9.29배/+829.4%, -74.1%, 회복 40.8%)과 재계산 일치하는지 검증한다.
"""
from datetime import date
from pathlib import Path

import pytest

from analytics.performance import (
    audit_daily_snapshot_claims,
    cumulative_return_pct,
    expectancy,
    max_drawdown,
    money_multiple,
    profit_factor,
    recovery_factor,
    required_recovery_pct,
    twrr,
    twrr_from_equity_flows,
    xirr,
)

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "plan_2_3_claims.json"


@pytest.fixture(scope="module")
def claims() -> dict:
    import json
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


# ------------------------------------------------------------ 산술 기본

def test_jpy_multiple_matches_plan(claims):
    # plan §2.3: 약 9.30배, +830.4%
    m = money_multiple(claims["start_jpy"], claims["final_jpy"])
    assert m == pytest.approx(9.3041547, abs=1e-6)
    assert cumulative_return_pct(claims["start_jpy"], claims["final_jpy"]) == pytest.approx(830.4155, abs=1e-3)


def test_usd_multiple_matches_plan(claims):
    # plan §2.3: 약 9.29배, +829.4%
    m = money_multiple(claims["start_usd"], claims["final_usd"])
    assert m == pytest.approx(9.2936667, abs=1e-6)
    assert cumulative_return_pct(claims["start_usd"], claims["final_usd"]) == pytest.approx(829.3667, abs=1e-3)


def test_day3_decline_matches_plan(claims):
    # plan §2.3: 3일 차 ¥246,011은 원금 대비 약 74.1% 낮음
    day3 = claims["daily"][2]["amount_jpy"]
    assert cumulative_return_pct(claims["start_jpy"], day3) == pytest.approx(-74.1041, abs=1e-3)


def test_required_recovery_from_29pct_dd():
    # plan §2.3: DD 29% → 회복 필요 수익률 약 40.8%
    assert required_recovery_pct(29.0) == pytest.approx(40.8451, abs=1e-3)


def test_required_recovery_bounds():
    assert required_recovery_pct(0.0) == 0.0
    with pytest.raises(ValueError):
        required_recovery_pct(100.0)


# ------------------------------------------------------------ MDD

def test_max_drawdown_known_curve():
    r = max_drawdown([100, 120, 90, 95, 60, 80])
    assert r.peak == 120 and r.trough == 60
    assert r.peak_index == 1 and r.trough_index == 4
    assert r.max_drawdown_pct == pytest.approx(50.0)


def test_max_drawdown_monotonic_up_is_zero():
    assert max_drawdown([1, 2, 3, 4]).max_drawdown_pct == 0.0


def test_max_drawdown_empty_raises():
    with pytest.raises(ValueError):
        max_drawdown([])


# ------------------------------------------------------ 입출금 조정 수익률

def test_twrr_simple():
    assert twrr([0.1, -0.2, 0.3]) == pytest.approx(0.144)


def test_twrr_from_equity_flows_deposit_at_boundary():
    # 1000 → (+400 입금) 1400 (손익 0) → 1680 (수익률 +20%) ⇒ TWRR 20%
    assert twrr_from_equity_flows([1000, 1400, 1680], [400, 0]) == pytest.approx(0.20)


def test_twrr_from_equity_flows_no_flows_equals_cumulative():
    assert twrr_from_equity_flows([1000, 1100, 1210], [0, 0]) == pytest.approx(0.21)


def test_xirr_one_year_exact():
    # 2019-01-01 -1000 → 2020-01-01 +1100 (365일) ⇒ 정확히 +10%
    r = xirr([(date(2019, 1, 1), -1000.0), (date(2020, 1, 1), 1100.0)])
    assert r == pytest.approx(0.10, abs=1e-6)


def test_xirr_multi_flow_npv_zero():
    flows = [(date(2020, 1, 1), -1000.0), (date(2020, 7, 1), -1000.0),
             (date(2021, 1, 1), 2300.0)]
    r = xirr(flows)
    assert r is not None
    d0 = flows[0][0]
    npv = sum(cf / (1.0 + r) ** ((d - d0).days / 365.0) for d, cf in flows)
    assert abs(npv) < 1e-6


def test_xirr_no_solution_returns_none():
    assert xirr([(date(2020, 1, 1), -100.0), (date(2021, 1, 1), -50.0)]) is None


# ------------------------------------------------------------ 거래 지표

def test_profit_factor():
    assert profit_factor([100, -50, 200, -100]) == pytest.approx(2.0)
    assert profit_factor([100, 50]) == float("inf")


def test_expectancy():
    assert expectancy([100, -50, 200, -100]) == pytest.approx(37.5)


def test_recovery_factor():
    assert recovery_factor(500.0, 250.0) == pytest.approx(2.0)


# --------------------------------------------------- 회계 감사 (plan §2.3)

def test_audit_day3_inconsistent_under_reading_a(claims):
    rows = audit_daily_snapshot_claims(
        claims["start_jpy"],
        [(d["label"], d["amount_jpy"], d["claimed_max_dd_pct"]) for d in claims["daily"]],
    )
    by_label = {r.label: r for r in rows}
    # 3일 차: 누적 고점(2,241,835) 대비 ¥246,011 → 최소 DD 89.03% vs 주장 18% → 불일치
    assert by_label["day3"].min_required_dd_pct == pytest.approx(89.0264, abs=1e-3)
    assert by_label["day3"].consistent_with_claimed_dd is False
    # 나머지 날짜는 해석 A에서 누적 DD 주장과 모순되지 않음
    for label in ("day1", "day2", "day4", "day5"):
        assert by_label[label].consistent_with_claimed_dd is True
    # 2일 차: 2,241,835→1,689,738 = -24.63% ≤ 주장 27%
    assert by_label["day2"].change_from_prev_pct == pytest.approx(-24.6277, abs=1e-3)
    # 4일 차: 246,011→2,095,529 = 하루 +751.8% (비정상 점프 — 리포트에서 플래그)
    assert by_label["day4"].change_from_prev_pct == pytest.approx(751.8026, abs=1e-2)


def test_audit_report_generation(claims, tmp_path):
    import run_claim_audit
    report = run_claim_audit.build_report(claims)
    # 감사 계산 결과가 리포트에 수치로 반영되어야 한다
    assert "89.03" in report          # day3 최소 필요 누적 DD
    assert "830.4" in report          # JPY 누적 수익률
    assert "829.4" in report          # USD 누적 수익률
    assert "40.8" in report           # DD 29% → 회복 40.8%
    assert "불일치" in report
    # 상태 태그 보존: 주장값은 CLAIMED, 원본 검증은 UNKNOWN
    assert "CLAIMED" in report and "UNKNOWN" in report
    # parity 금지 원칙 명시 (설계 Success Criteria)
    assert "parity" in report
