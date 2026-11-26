"""입출금 조정 성과 지표와 성과 주장 회계 감사 (plan §7.2, §2.3).

독립 연구 구현 — OFSV3 원본이 아니다. 산출 수치는 모두 상태 태그와 함께 사용하며,
이 모듈의 계산 자체는 TESTED(단위 테스트로 검증된 산술)다. 입력 데이터의 출처
상태(CLAIMED 등)는 호출자가 유지한다.

정의 (plan §7.2):
- TWRR: 기간별 시간가중 수익률 (경계 시점 현금흐름 가정)
- XIRR: 날짜별 현금흐름 기반 연율화 수익률, (1+r)^(days/365) 할인
- MDD: Equity 고점 대비 이후 최저점의 최대 낙폭 (주 평가값은 Equity 기준)
- Recovery factor: 순이익 / 최대 낙폭(현금)
- Profit Factor: 총 이익 / |총 손실|
- Expectancy: 거래당 기대 손익 (비용 포함 거래 손익 기준)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Sequence

YEAR_DAYS = 365.0


# ---------------------------------------------------------------- 산술 기본

def money_multiple(start: float, end: float) -> float:
    if start <= 0:
        raise ValueError("start must be positive")
    return end / start


def cumulative_return_pct(start: float, end: float) -> float:
    return (money_multiple(start, end) - 1.0) * 100.0


def required_recovery_pct(drawdown_pct: float) -> float:
    """고점 대비 drawdown_pct(%) 낙폭 후 원상복구에 필요한 수익률(%).

    예: DD 29% -> 0.29/0.71 = 40.85% (plan §2.3 조건부 수학 설명).
    """
    if not 0.0 <= drawdown_pct < 100.0:
        raise ValueError("drawdown_pct must be in [0, 100)")
    return drawdown_pct / (100.0 - drawdown_pct) * 100.0


# ---------------------------------------------------------------- Equity 곡선

@dataclass(frozen=True)
class DrawdownResult:
    peak: float
    trough: float
    peak_index: int
    trough_index: int
    max_drawdown_pct: float  # 양수 퍼센트 (50.0 == -50%)


def max_drawdown(equity: Sequence[float]) -> DrawdownResult:
    """Equity 시계열의 고점→이후 최저점 최대 낙폭. 빈 입력 금지."""
    if not equity:
        raise ValueError("equity must not be empty")
    peak = equity[0]
    peak_i = 0
    best = DrawdownResult(peak=equity[0], trough=equity[0], peak_index=0,
                          trough_index=0, max_drawdown_pct=0.0)
    for i, v in enumerate(equity):
        if v > peak:
            peak, peak_i = v, i
        dd = (1.0 - v / peak) * 100.0 if peak > 0 else 0.0
        if dd > best.max_drawdown_pct:
            best = DrawdownResult(peak=peak, trough=v, peak_index=peak_i,
                                  trough_index=i, max_drawdown_pct=dd)
    return best


# ------------------------------------------------------- 입출금 조정 수익률

def twrr(period_returns: Sequence[float]) -> float:
    """기간 수익률 열(소수)에서 시간가중 누적 수익률(소수)."""
    g = 1.0
    for r in period_returns:
        g *= 1.0 + r
    return g - 1.0


def twrr_from_equity_flows(equity_points: Sequence[float],
                           flows: Sequence[float]) -> float:
    """경계 시점 Equity와 현금흐름에서 TWRR.

    flows[i]는 equity_points[i] 관측 직후(다음 기간 시작) 발생한 순현금흐름
    (입금 +, 출금 -). 기간 i의 수익률 = (E_i - (E_{i-1} + F_i)) / (E_{i-1} + F_i).
    flows는 equity_points[1:]와 길이가 같아야 한다.
    """
    if len(equity_points) < 2:
        raise ValueError("need at least two equity points")
    if len(flows) != len(equity_points) - 1:
        raise ValueError("flows must align with period boundaries")
    returns = []
    for i, flow in enumerate(flows):
        base = equity_points[i] + flow
        if base <= 0:
            raise ValueError("non-positive base equity after flow")
        returns.append((equity_points[i + 1] - base) / base)
    return twrr(returns)


def xirr(cashflows: Sequence[tuple[date, float]],
         tol: float = 1e-10, max_iter: int = 300) -> float | None:
    """날짜·현금흐름 열로 NPV=0 연율(소수)을 구한다. 해 없으면 None.

    투자자 부호 규약: 입금(투자)=음수, 출금·최종가치=양수.
    할인식: cf / (1+r)^((d-d0)/365).
    """
    if not cashflows:
        raise ValueError("cashflows must not be empty")
    flows = sorted(cashflows, key=lambda x: x[0])
    if all(cf > 0 for _, cf in flows) or all(cf < 0 for _, cf in flows):
        return None
    d0 = flows[0][0]

    def npv(rate: float) -> float:
        return sum(cf / (1.0 + rate) ** ((d - d0).days / YEAR_DAYS)
                   for d, cf in flows)

    lo, hi = -0.99, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    while f_lo * f_hi > 0 and hi < 1e12:
        hi *= 10.0
        f_hi = npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol or (hi - lo) / 2.0 < tol:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0


# ------------------------------------------------------------- 거래 지표

def profit_factor(trade_pnls: Sequence[float]) -> float:
    gains = sum(p for p in trade_pnls if p > 0)
    losses = -sum(p for p in trade_pnls if p < 0)
    if losses == 0:
        return float("inf") if gains > 0 else float("nan")
    return gains / losses


def expectancy(trade_pnls: Sequence[float]) -> float:
    if not trade_pnls:
        raise ValueError("no trades")
    return sum(trade_pnls) / len(trade_pnls)


def recovery_factor(net_pnl: float, max_drawdown_cash: float) -> float:
    if max_drawdown_cash <= 0:
        return float("inf") if net_pnl > 0 else float("nan")
    return net_pnl / max_drawdown_cash


# --------------------------------------------------- 성과 주장 회계 감사

@dataclass(frozen=True)
class SnapshotAuditRow:
    label: str
    amount: float
    claimed_max_dd_pct: float | None
    change_from_prev_pct: float | None
    change_from_start_pct: float
    min_required_dd_pct: float
    consistent_with_claimed_dd: bool | None


def audit_daily_snapshot_claims(
    start_amount: float,
    daily: Sequence[tuple[str, float, float | None]],
    tol_pct: float = 0.05,
) -> list[SnapshotAuditRow]:
    """일별 표시 금액을 '동일 계좌·동일 기준 Equity 스냅샷', Max DD를
    '해당 시점까지 누적 고점→저점'으로 읽는 경우(해석 A)의 정합성 검사.

    min_required_dd_pct: 그 해석에서 어떤 누적 DD 지표도 최소 이만큼은 보여야
    함을 뜻한다. claimed < min_required - tol면 불일치.
    (해석 B: Max DD가 당일 intraday 전용이면 누적 경로를 제약하지 않는다 —
    리포트에서 조건부로만 서술한다.)
    """
    rows: list[SnapshotAuditRow] = []
    prev = start_amount
    peak = start_amount
    for label, amount, claimed in daily:
        peak = max(peak, amount)
        min_dd = (1.0 - amount / peak) * 100.0
        consistent = None if claimed is None else (claimed + tol_pct >= min_dd)
        rows.append(SnapshotAuditRow(
            label=label,
            amount=amount,
            claimed_max_dd_pct=claimed,
            change_from_prev_pct=(amount / prev - 1.0) * 100.0,
            change_from_start_pct=(amount / start_amount - 1.0) * 100.0,
            min_required_dd_pct=min_dd,
            consistent_with_claimed_dd=consistent,
        ))
        prev = amount
    return rows
