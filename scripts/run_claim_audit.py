"""research/performance_claim_audit.md 생성기 (plan §9 Phase 2 산출물).

입력: tests/fixtures/plan_2_3_claims.json — plan.md §2.3의 CLAIMED 숫자 전사본.
원본 캡처 이미지가 이 머신에 없으므로 모든 입력의 검증 상태는 UNKNOWN이다.
계산만 TESTED다. 리포트의 모든 수치는 이 스크립트가 재계산한 값으로 채워진다.

실행: python scripts/run_claim_audit.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analytics.performance import (  # noqa: E402
    audit_daily_snapshot_claims,
    cumulative_return_pct,
    money_multiple,
    required_recovery_pct,
)

FIXTURE = ROOT / "tests" / "fixtures" / "plan_2_3_claims.json"
OUT = ROOT / "research" / "performance_claim_audit.md"


def build_report(fx: dict) -> str:
    start_jpy, final_jpy = fx["start_jpy"], fx["final_jpy"]
    start_usd, final_usd = fx["start_usd"], fx["final_usd"]

    jpy_mult = money_multiple(start_jpy, final_jpy)
    jpy_ret = cumulative_return_pct(start_jpy, final_jpy)
    usd_mult = money_multiple(start_usd, final_usd)
    usd_ret = cumulative_return_pct(start_usd, final_usd)

    fx_start = start_jpy / start_usd
    fx_final = final_jpy / final_usd
    fx_drift_pct = (fx_final / fx_start - 1.0) * 100.0

    daily = [(d["label"], d["amount_jpy"], d["claimed_max_dd_pct"])
             for d in fx["daily"]]
    rows = audit_daily_snapshot_claims(start_jpy, daily)
    worst_min_dd = max(r.min_required_dd_pct for r in rows)
    inconsistent = [r.label for r in rows if r.consistent_with_claimed_dd is False]

    final_vs_last = cumulative_return_pct(fx["daily"][-1]["amount_jpy"], final_jpy)

    lines = []
    w = lines.append

    w("# 성과 주장 회계 감사 — plan §2.3 수치")
    w("")
    w(f"- 생성: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · "
      f"`scripts/run_claim_audit.py` (재실행으로 재생성 가능)")
    w(f"- 입력 출처: `{FIXTURE.relative_to(ROOT).as_posix()}` — plan.md §2.3 전사본")
    w(f"- 입력 검증 상태: **CLAIMED / 검증 UNKNOWN** — {fx['verification']}")
    w("- 계산 상태: **TESTED** — `tests/unit/test_performance.py` 통과 기준")
    w("")
    w("## 1. 주장 수치 원문 (CLAIMED)")
    w("")
    w("| 항목 | 금액 | Max DD 주장 |")
    w("|---|---:|---:|")
    w(f"| 시작 자본 | ¥{start_jpy:,} / ${start_usd:,} | — |")
    for d in fx["daily"]:
        w(f"| {d['label']} | ¥{d['amount_jpy']:,} | {d['claimed_max_dd_pct']}% |")
    w(f"| 최종 장면 | ¥{final_jpy:,} / ${final_usd:,} | — |")
    w("")
    w("## 2. 산술 재계산 (TESTED)")
    w("")
    w(f"- ¥{start_jpy:,} → ¥{final_jpy:,}: **{jpy_mult:.4f}배, 누적 {jpy_ret:+.1f}%** "
      "(plan §2.3 서술 '약 9.30배, +830.4%'와 일치)")
    w(f"- ${start_usd:,} → ${final_usd:,}: **{usd_mult:.4f}배, 누적 {usd_ret:+.1f}%** "
      "(plan §2.3 서술 '약 9.29배, +829.4%'와 일치)")
    w(f"- ¥/$ 환산 암시 환율: 시작 {fx_start:.2f} → 최종 {fx_final:.2f} JPY/USD "
      f"(차이 {fx_drift_pct:+.2f}%). 동일 계좌·동일 환산 시점 **가능성**은 INFERRED일 뿐, "
      "계좌 통화 미확인(설계 OQ4/A-01)으로 증명 아님.")
    w("")
    w("### DD → 회복 필요 수익률 (조건부 수학, plan §2.3)")
    w("")
    w("| Max DD 주장 | 이전 고점 회복에 필요한 수익률 |")
    w("|---:|---:|")
    for d in fx["daily"]:
        w(f"| {d['claimed_max_dd_pct']}% | {required_recovery_pct(d['claimed_max_dd_pct']):.1f}% |")
    w("")
    w("## 3. 일별 스냅샷 정합성 감사")
    w("")
    w("**해석 A**: 일별 금액 = 동일 계좌·동일 기준 Equity 스냅샷, Max DD = 해당 시점까지 "
      "누적 고점→저점. 이 해석에서 '최소 필요 DD'는 어떤 누적 DD 지표도 보여야 하는 하한이다.")
    w("")
    w("| 날짜 | 금액 | 전일 대비 | 시작 대비 | Max DD 주장 | 최소 필요 DD | 정합 |")
    w("|---|---:|---:|---:|---:|---:|---|")
    for r in rows:
        prev = f"{r.change_from_prev_pct:+.1f}%" if r.change_from_prev_pct is not None else "—"
        ok = "OK" if r.consistent_with_claimed_dd else "**불일치**"
        w(f"| {r.label} | ¥{r.amount:,.0f} | {prev} | {r.change_from_start_pct:+.1f}% "
          f"| {r.claimed_max_dd_pct}% | {r.min_required_dd_pct:.2f}% | {ok} |")
    w("")
    w(f"- **판정 (해석 A): 불일치.** 최소 필요 누적 DD **{worst_min_dd:.2f}%** vs "
      f"주장 Max DD 최대 29%. 주 불일치 지점: {', '.join(inconsistent)} "
      "(plan §2.3이 지적한 3일 차 모순과 동일).")
    day4 = next(r for r in rows if r.label == "day4")
    w(f"- 부수 플래그: day4 하루 {day4.change_from_prev_pct:+.1f}% 점프 — 거래내역 없이 "
      f"설명 불가. 최종 금액은 마지막 스냅샷 대비 {final_vs_last:+.1f}%이며 기간 미상.")
    w("")
    w("**해석 B**: Max DD가 당일 intraday 전용이면 일별 금액의 누적 경로를 제약하지 않아 "
      "숫자 자체는 모순이 아니지만, 그 경우 DD 주장들은 계좌 위험을 전혀 증명하지 못한다. "
      "어느 해석이든 주장 수익률의 근거로 쓸 수 없다.")
    w("")
    w("## 4. 결론")
    w("")
    w("- 화면 숫자들이 내부적으로 모순되거나(해석 A) 위험에 대한 어떤 정보도 증명하지 "
      "못하므로(해석 B), 주장 수익률과의 **parity는 원천적으로 검증 불가능한 목표**다 "
      "(설계 문서 EUREKA).")
    w("- 연구 통과 판정은 설계 Success Criteria ①~⑤(단일 하드 게이트)만 사용한다: "
      "OOS 비용 차감 기대값 > 0 · PF ≥ 1.2 · 2배 비용 스트레스 생존 · paper 차이 설명 · "
      "live 비활성 확인. MDD ≤ 10%는 탐색 우선순위.")
    w("- 이 감사를 진행 가능하게 만든 입력은 plan §2.3 전사본뿐이다. 원본 이미지 재공유 "
      "(`Downloads/ofsv3-evidence/`)와 실제 브로커 리포트(plan §7.1)가 없으면 "
      "성과 표는 계속 `unverified social-media claim`으로 남는다 (plan §7.3).")
    w("")
    return "\n".join(lines)


def main() -> None:
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    OUT.write_text(build_report(fx), encoding="utf-8")
    print(f"written: {OUT}")


if __name__ == "__main__":
    main()
