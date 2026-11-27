"""Phase 8g — walk-forward OOS + 비용 2배 스트레스 (복합 레짐 미세조정: PF 1.2 돌파 타겟).

게이트 기준은 **숫자 열람 전** 사전등록: research/phase8g_preregistration.md (커밋 전 작성).
판정 변형: G0(대조 고정 브레이크아웃), G1(기준선 복합 레짐 원본), G2(개선안: 횡보 필터 강화 + 추세 미세조정).
산출물: research/phase8g_walkforward.md
"""
import math
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # noqa: E402

from backtest.engine import Backtester  # noqa: E402
from data.pipeline import Candle, load_broker_csv  # noqa: E402
from execution.execution import CostModel  # noqa: E402
from risk.risk import LimitConfig, SizingConfig  # noqa: E402
from signals.signals import SignalConfig, make_strategy  # noqa: E402

RAW = ROOT / "data/raw/GOLD_M15_XMdemo_20261127-2256_v2.csv"
OUT = ROOT / "research/phase8g_walkforward.md"

SIZ = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                   volume_step=0.01, volume_min=0.01, volume_max=50.0)
LIM = LimitConfig(max_daily_loss_pct=1.0, max_equity_drawdown_pct=5.0, max_open_positions=3)
INIT = 10_000.0
WARM = 500  # 세그먼트 시작 전 warm-up 봉 수 (ADX/BB/RSI 캐시 워밍 포함)

# 사전등록 변형 (Phase 8~8f와 동일 분할)
VARIANTS = {
    "G0 대조(고정 브레이크아웃)": SignalConfig(use_trend=False, use_volume=False, use_vol_block=False,
                                                entry_mode="breakout", use_composite_regime=False),
    "G1 기준선(복합 레짐 Phase 8f 원본)": SignalConfig(use_trend=False, use_volume=False, use_vol_block=False,
                                                       entry_mode="breakout", use_composite_regime=True,
                                                       adx_period=14, adx_threshold=25.0,
                                                       # 추세 레짐 (Phase 8f 원본 값으로 명시적 오버라이드)
                                                       trend_atr_stop_mult=3.0,
                                                       trend_trailing_atr_mult=2.0,
                                                       trend_tp_r_multiples=((2.0, 0.5),),
                                                       trend_max_hold_bars=200,
                                                       # 횡보 레짐 (Phase 8f 원본 값으로 명시적 오버라이드)
                                                       range_atr_stop_mult=1.2,
                                                       range_trailing_atr_mult=None,
                                                       range_tp_r_multiples=((1.0, 1.0),),
                                                       range_max_hold_bars=48,
                                                       # BB+RSI (Phase 8f 원본 값으로 명시적 오버라이드)
                                                       bb_period=20, bb_mult=2.0,
                                                       rsi_period=14, rsi_oversold=30.0, rsi_overbought=70.0,
                                                       # Phase 8g 필터 비활성화 (Phase 8f 재현)
                                                       range_bb_width_min_pct=0.0,
                                                       range_adx_max=25.0),
    "G2 개선안(Phase 8g: 필터 강화 + 미세조정)": SignalConfig(use_trend=False, use_volume=False, use_vol_block=False,
                                                               entry_mode="breakout", use_composite_regime=True,
                                                               adx_period=14, adx_threshold=25.0),
    # G2는 SignalConfig 기본값(=Phase 8g 값) 사용:
    # trend_trailing_atr_mult=1.8, trend_tp_r_multiples=((1.8,0.4),), trend_max_hold_bars=150
    # range_max_hold_bars=36, rsi_oversold=25.0, rsi_overbought=75.0
    # range_bb_width_min_pct=0.005, range_adx_max=20.0
}

SEGMENTS = [(f"2026-{m:02d}", datetime(2026, m, 1), datetime(2026, m + 1, 1)) for m in range(2, 12)]


def seg_stats(trades: list, marks) -> dict:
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

    L = ["# Phase 8g walk-forward OOS — 복합 레짐 미세조정 (PF 1.2 돌파 타겟) 게이트 판정 (TESTED: 우리 코드 계산)", "",
         "- 게이트 기준: `research/phase8g_preregistration.md` (숫자 열람 전 커밋).",
         f"- 세그먼트: 월별 10개(2026-02~11) · warm-up {WARM}봉 · 세그당 독립 10,000 USD · 진입시각 기준 귀속",
         "- Phase 8~8f와 **동일 분할·동일 데이터·동일 게이트 수치**로 비교 가능하게 함.",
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

    # --- 게이트 판정 (G0, G1, G2 각각) ---
    L += ["## 게이트 판정 — G0/G1/G2", ""]
    all_pass = []
    for vname in ["G0 대조(고정 브레이크아웃)", "G1 기준선(복합 레짐 Phase 8f 원본)", "G2 개선안(Phase 8g: 필터 강화 + 미세조정)"]:
        _, p1, t1, _ = results[vname]["cost1"]
        _, p2, t2, ev2 = results[vname]["cost2"]
        rows2 = results[vname]["cost2"][0]

        g1 = p1["exp"] == p1["exp"] and p1["exp"] > 0
        g2 = (p1["pf"] == p1["pf"] and p1["pf"] >= 1.2 and p1["n"] >= 30
              and p1["top5"] == p1["top5"] and p1["top5"] <= 0.60)
        g3a = all(st is not None and st["final"] > 0 for _, st in rows2)
        g3b = not any("마진부족" in e for e in ev2)
        max_lot_trade = max((t.lots for t in t2), default=0.0)
        g3c = all(st is None or st["max_lots"] <= 3 * max_lot_trade + 1e-9 for _, st in rows2)
        g3 = g3a and g3b and g3c

        passed = g1 and g2 and g3
        all_pass.append((vname, passed, g1, g2, g3, p1, p2))

        L.append(f"### {vname}")
        L.append(f"- ① 기대값>0: **{'PASS' if g1 else 'FAIL'}** — expectancy {f(p1['exp'])} (n={p1['n']})")
        L.append(f"- ② PF≥1.2·n≥30·top5≤60%: **{'PASS' if g2 else 'FAIL'}** — PF {f(p1['pf'])}, n {p1['n']}, top5 {f(p1['top5'])}")
        L.append(f"- ③ 비용2배: **{'PASS' if g3 else 'FAIL'}** — (a)전세그 final>0: {g3a} (b)마진부족없음: {g3b} (c)노출≤3×최대: {g3c}")
        L.append(f"- **종합: {'PASS → Phase 9 후보' if passed else 'FAIL'}**")
        L.append("")

    # 종합 요약
    L += ["## 종합 요약 (사전등록 §5 게이트 기준 불변)", ""]
    for vname, passed, g1, g2, g3, p1, p2 in all_pass:
        status = "✅ PASS" if passed else "❌ FAIL"
        L.append(f"- {vname}: {status} (①{'' if g1 else '✗'} ②{'' if g2 else '✗'} ③{'' if g3 else '✗'}) "
                 f"| exp={f(p1['exp'])} PF={f(p1['pf'])} top5={f(p1['top5'])} | cost2 net={f(p2['net'])}")

    passed_any = any(p[1] for p in all_pass)
    L += ["", f"### 최종: **{'일부 변형 통과 — Phase 9 paper 후보' if passed_any else '전부 게이트 미달 — 다음 탐색 설계'}**"]

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"report: {OUT}")
    for vname, passed, g1, g2, g3, p1, p2 in all_pass:
        print(f"{vname:45s} ①{'' if g1 else '✗'} ②{'' if g2 else '✗'} ③{'' if g3 else '✗'} -> {'PASS' if passed else 'FAIL'} "
              f"| exp={f(p1['exp'])} PF={f(p1['pf'])} top5={f(p1['top5'])} cost2net={f(p2['net'])}")


if __name__ == "__main__":
    main()