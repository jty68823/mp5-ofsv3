"""Phase 8 — walk-forward OOS + 비용 2배 스트레스.

게이트 기준은 **숫자 열람 전** 사전등록: research/phase8_preregistration.md (commit cf89dc2).
판정 대상은 B(H-02rev: trend 필터 없음). A(baseline)는 대조군.
산출물: research/phase8_walkforward.md
"""
import math
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # noqa: E402

from backtest.engine import Backtester, Trade  # noqa: E402
from data.pipeline import Candle, load_broker_csv  # noqa: E402
from execution.execution import CostModel  # noqa: E402
from risk.risk import LimitConfig, SizingConfig  # noqa: E402
from signals.signals import SignalConfig, make_strategy  # noqa: E402

RAW = ROOT / "data/raw/GOLD_M15_XMdemo_20261127-2256_v2.csv"
OUT = ROOT / "research/phase8_walkforward.md"

SIZ = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                   volume_step=0.01, volume_min=0.01, volume_max=50.0)
LIM = LimitConfig(max_daily_loss_pct=1.0, max_equity_drawdown_pct=5.0, max_open_positions=3)
INIT = 10_000.0
WARM = 500  # 세그먼트 시작 전 warm-up 봉 수 (H-04 훈련 창 384봉 포함)

VARIANTS = {
    "A baseline(대조)": SignalConfig(),
    "B H-02rev(trend 없음)": SignalConfig(use_trend=False),
}

# 사전등록 분할: 2026-02 ~ 2026-11 월별 10 세그먼트
SEGMENTS = [(f"2026-{m:02d}", datetime(2026, m, 1), datetime(2026, m + 1, 1)) for m in range(2, 12)]


def seg_stats(trades: list[Trade], marks) -> dict:
    nets = [t.net for t in trades]
    gp = sum(n for n in nets if n > 0)
    gl = -sum(n for n in nets if n <= 0)
    pf = gp / gl if gl > 0 else (math.inf if gp > 0 else math.nan)
    total = sum(nets)
    top5 = sum(sorted(nets, reverse=True)[:5]) / total if (nets and total > 0) else math.nan
    mdd, peak = 0.0, None
    for m in marks:
        peak = m.equity if peak is None else max(peak, m.equity)
        if peak > 0:
            mdd = max(mdd, (peak - m.equity) / peak * 100.0)
    return {"n": len(trades), "net": total, "pf": pf,
            "exp": total / len(nets) if nets else math.nan,
            "top5": top5, "mdd": mdd,
            "max_lots": max((m.open_lots for m in marks), default=0.0)}


def run_variant(candles, cost, scfg, bt_kw):
    """세그먼트별 독립 백테스트 → (세그먼트 행, 풀 trade/이벤트)."""
    rows, pooled_trades, all_events = [], [], []
    for label, s, e in SEGMENTS:
        i0 = next((i for i, c in enumerate(candles) if c.open_time >= s), None)
        i1 = next((i for i, c in enumerate(candles) if c.open_time >= e), len(candles))
        if i0 is None or i1 - i0 < 10:
            rows.append((label, None))
            continue
        lo = max(0, i0 - WARM)
        res = Backtester(cost, SIZ, LIM, INIT, **bt_kw).run(candles[lo:i1], make_strategy(scfg))
        oos_t = [t for t in res.trades if t.entry_time >= s]
        oos_m = [m for m in res.marks if m.time >= s]
        st = seg_stats(oos_t, oos_m)
        st["final"] = res.final_balance
        st["margin_ev"] = sum(1 for ev in res.events if "마진부족" in ev)
        st["halted"] = any(ev.startswith("MDD") for ev in res.events)
        rows.append((label, st))
        pooled_trades += oos_t
        all_events += res.events
    pooled = seg_stats(pooled_trades, [])
    return rows, pooled, pooled_trades, all_events


def main() -> None:
    meta, candles = load_broker_csv(RAW)
    cost = CostModel.from_meta(meta)
    cost2 = replace(cost, cost_multiplier=2.0)
    bt_kw = dict(leverage=float(meta.get("account_leverage", 0)) or None, swap_triple_weekday=2)

    results = {}
    for name, scfg in VARIANTS.items():
        results[name] = {
            "cost1": run_variant(candles, cost, scfg, bt_kw),
            "cost2": run_variant(candles, cost2, scfg, bt_kw),
        }

    def f(x, nd=2):
        return "—" if x != x else f"{x:.{nd}f}"

    L = ["# Phase 8 walk-forward OOS — 게이트 판정 (TESTED: 우리 코드 계산)", "",
         "- 게이트 기준: `research/phase8_preregistration.md` (cf89dc2, 숫자 열람 전 커밋). 판정 대상 = **B**.",
         f"- 세그먼트: 월별 10개(2026-02~11) · warm-up {WARM}봉 · 세그먼트당 독립 10,000 USD · 진입시각 기준 귀속",
         "- 아티팩트(고지): 세그먼트 끝에서 오픈 포지션 강제 청산(end_of_data) — 경계 근처 trade는 절단 영향.",
         ""]
    for name in VARIANTS:
        for ck, clabel in (("cost1", "비용포함"), ("cost2", "비용2배")):
            rows, pooled, _, events = results[name][ck]
            L += [f"## {name} — {clabel}", "",
                  "| 세그 | n | 순손익 | PF | MDD% | 최종 | halt |",
                  "|---|---|---|---|---|---|---|"]
            for label, st in rows:
                if st is None:
                    L.append(f"| {label} | 데이터 없음 | | | | | |")
                    continue
                L.append(f"| {label} | {st['n']} | {f(st['net'])} | {f(st['pf'])} "
                         f"| {f(st['mdd'],1)} | {f(st['final'])} | {'Y' if st['halted'] else 'n'} |")
            L.append(f"| **풀** | **{pooled['n']}** | **{f(pooled['net'])}** | **{f(pooled['pf'])}** "
                     f"| — | 기대 {f(pooled['exp'])} · top5 {f(pooled['top5'])} | |")
            L.append("")

    # --- 게이트 판정 (B) ---
    _, pB1, tB1, _ = results["B H-02rev(trend 없음)"]["cost1"]
    _, pB2, tB2, evB2 = results["B H-02rev(trend 없음)"]["cost2"]
    rowsB2 = results["B H-02rev(trend 없음)"]["cost2"][0]

    g1 = pB1["exp"] == pB1["exp"] and pB1["exp"] > 0
    g2 = (pB1["pf"] == pB1["pf"] and pB1["pf"] >= 1.2 and pB1["n"] >= 30
          and pB1["top5"] == pB1["top5"] and pB1["top5"] <= 0.60)
    g3a = all(st is not None and st["final"] > 0 for _, st in rowsB2)
    g3b = not any("마진부족" in e for e in evB2)
    max_lot_trade = max((t.lots for t in tB2), default=0.0)
    g3c = all(st is None or st["max_lots"] <= 3 * max_lot_trade + 1e-9 for _, st in rowsB2)
    g3 = g3a and g3b and g3c

    posB1 = sum(1 for _, st in results["B H-02rev(trend 없음)"]["cost1"][0] if st and st["net"] > 0)
    L += ["## 게이트 판정 — B(H-02rev)", "",
          f"- ① 기대값>0(비용차감 OOS): **{'PASS' if g1 else 'FAIL'}** — pooled expectancy {f(pB1['exp'])} (n={pB1['n']})",
          f"- ② PF≥1.2 · n≥30 · top5≤60%: **{'PASS' if g2 else 'FAIL'}** — PF {f(pB1['pf'])}, n {pB1['n']}, top5 {f(pB1['top5'])}",
          f"- ③ 비용2배: **{'PASS' if g3 else 'FAIL'}** — (a)전 세그 final>0: {g3a} · (b)마진부족 없음: {g3b} "
          f"· (c)노출≤3×최대랏({f(3*max_lot_trade)}): {g3c}",
          f"- 보조: 양(+) 세그먼트 {posB1}/10 (게이트 아님)",
          f"- ④ paper 차이 설명: Phase 9 유보 · ⑤ live 비활성: `tests/unit/test_safety_gates.py`",
          "",
          f"### 종합: **{'B 통과 — Phase 9 paper 후보' if (g1 and g2 and g3) else 'B 게이트 미달 — H-02rev 기각 절차(사전등록 §6)'}**",
          ""]

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"report: {OUT}")
    print(f"B cost1: n={pB1['n']} exp={f(pB1['exp'])} pf={f(pB1['pf'])} top5={f(pB1['top5'])} | "
          f"B cost2: n={pB2['n']} net={f(pB2['net'])}")
    print(f"gate1={g1} gate2={g2} gate3={g3} -> {'PASS' if g1 and g2 and g3 else 'FAIL'}")


if __name__ == "__main__":
    main()
