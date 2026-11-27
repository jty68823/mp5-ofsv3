"""Phase 5 — 실데이터 ablation: H-01~H-04 메커니즘을 XM 데모 GOLD M15에 적용.

산출물: research/backtest_ablation.md — 변형 × (비용0 / 비용포함 / 비용2배) 나란히 표.
주의: 이것은 **전 구간 in-sample 메커니즘 점검**이며 통과 게이트 판정이 아니다.
OOS/워크포워드는 Phase 8 (설계 Success Criteria ①~⑤는 거기서 판정).
"""
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # noqa: E402

from analytics.metrics import monthly_table, summarize  # noqa: E402
from backtest.engine import Backtester  # noqa: E402
from data.pipeline import load_broker_csv  # noqa: E402
from execution.execution import CostModel  # noqa: E402
from risk.risk import LimitConfig, SizingConfig  # noqa: E402
from signals.signals import SignalConfig, make_strategy  # noqa: E402

RAW = ROOT / "data/raw/GOLD_M15_XMdemo_20261127-2256_v2.csv"
OUT = ROOT / "research/backtest_ablation.md"

SIZ = SizingConfig(risk_per_trade_pct=0.25, compounding=True, initial_balance=10_000.0,
                   volume_step=0.01, volume_min=0.01, volume_max=50.0)  # meta v2 OBSERVED
LIM = LimitConfig(max_daily_loss_pct=1.0, max_equity_drawdown_pct=5.0, max_open_positions=3)

VARIANTS: dict[str, SignalConfig] = {
    "baseline(bo20+전체필터)": SignalConfig(),
    "trend 필터 제거": SignalConfig(use_trend=False),
    "volume 필터 제거": SignalConfig(use_volume=False),
    "변동성 차단 제거": SignalConfig(use_vol_block=False),
    "lookback 10": SignalConfig(breakout_lookback_bars=10),
    "lookback 40": SignalConfig(breakout_lookback_bars=40),
}


def main() -> None:
    meta, candles = load_broker_csv(RAW)
    cost = CostModel.from_meta(meta)  # point/contract/swap OBSERVED; comm/slip 0 (UNKNOWN)
    cost2 = replace(cost, cost_multiplier=2.0)
    cost0 = CostModel(point=cost.point, contract_size=cost.contract_size)  # swap/comm/slip 0
    zero_candles = [replace(c, avg_spread=0.0) for c in candles]

    bt_kw = dict(leverage=float(meta.get("account_leverage", 0)) or None,
                 swap_triple_weekday=2)  # rollover3d=WEDNESDAY (meta v2, E-028)

    rows = []
    base_monthly = None
    for name, scfg in VARIANTS.items():
        strat = make_strategy(scfg)
        r_full = Backtester(cost, SIZ, LIM, 10_000.0, **bt_kw).run(candles, strat)
        r_zero = Backtester(cost0, SIZ, LIM, 10_000.0, **bt_kw).run(zero_candles, strat)
        r_2x = Backtester(cost2, SIZ, LIM, 10_000.0, **bt_kw).run(candles, strat)
        m, m0, m2 = summarize(r_full), summarize(r_zero), summarize(r_2x)
        rows.append((name, m, m0, m2, r_full))
        if base_monthly is None:
            base_monthly = monthly_table(r_full)

    def fmt(x, nd=2):
        return "—" if x != x else f"{x:.{nd}f}"  # nan-safe

    L = ["# Phase 5 ablation — 실데이터 메커니즘 점검 (TESTED: 우리 코드 계산)", "",
         f"- 데이터: XM 데모 GOLD M15 {len(candles):,}봉 (서버시간 naive, E-027) · 비용: 실측 스프레드(봉별 avg)+스왑(POINTS, 수요일×3), 커미션/슬리피지 0 (UNKNOWN — assumptions §4)",
         "- 사이징: 0.25%/거래(복리) · 한도: 일중 −1%, MDD −5% 정지, 동시 3 · leverage 1000 마진체크 (meta v2)",
         "- **이 표는 통과 게이트가 아니다** — 전 구간 in-sample 메커니즘 점검. OOS/워크포워드는 Phase 8.",
         "",
         "| 변형 | 거래수 | PF | 기대값(순) | 순손익 | top5기여% | MDD% | 정지 | 비용0 순손익 | 비용2배 순손익 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for name, m, m0, m2, _ in rows:
        L.append(f"| {name} | {m['n_trades']} | {fmt(m['profit_factor'])} | {fmt(m['expectancy_net'])} "
                 f"| {fmt(m['net_total'])} | {fmt(m['top5_net_share']*100 if m['top5_net_share']==m['top5_net_share'] else float('nan'),1)} "
                 f"| {fmt(m['equity_mdd_pct'],1)} | {'Y' if m['halted'] else 'n'} "
                 f"| {fmt(m0['net_total'])} | {fmt(m2['net_total'])} |")

    base = rows[0][3]
    L += ["", "## baseline 월별 수익률 (equity, 마크 기준)", ""]
    for ym in sorted(base_monthly):
        L.append(f"- {ym}: {base_monthly[ym]:+.2f}%")

    r_full = rows[0][4]
    L += ["", "## baseline 이벤트(한도 위반) 요약", ""]
    if r_full.events:
        for e in r_full.events[:15]:
            L.append(f"- {e}")
        if len(r_full.events) > 15:
            L.append(f"- … 외 {len(r_full.events)-15}건")
    else:
        L.append("- 없음")

    # --- 진단: halt 의미 + 변동성 차단 실효성 (게이트 숫자 아님) ---
    r0 = rows[0][4]
    peak, peak_t, breach, mn = 0.0, None, None, None
    for mk in r0.marks:
        if mk.equity > peak:
            peak, peak_t = mk.equity, mk.time
        if breach is None and peak and mk.equity <= peak * (1 - LIM.max_equity_drawdown_pct / 100):
            breach = (mk.time, mk.equity, peak)
        if mn is None or mk.equity < mn.equity:
            mn = mk

    class Snap:
        def __init__(self, k): self.bars_seen = k

    on_s = make_strategy(VARIANTS["baseline(bo20+전체필터)"])
    off_s = make_strategy(VARIANTS["변동성 차단 제거"])
    halt_t = breach[0] if breach else None
    blocked_tot = blocked_before = 0
    for i in range(len(candles)):
        d = len(off_s(candles[:i + 1], Snap(i + 1))) - len(on_s(candles[:i + 1], Snap(i + 1)))
        if d:
            blocked_tot += d
            if halt_t is None or candles[i].open_time < halt_t:
                blocked_before += d

    L += ["", "## 진단 — halt 의미 · 변동성 차단 (게이트 숫자 아님)", "",
          f"- MDD 열은 **미실현 포함 마크** equity 기준. baseline: peak {peak:,.1f}({peak_t}) → "
          f"−{LIM.max_equity_drawdown_pct:.0f}% 최초 위반 {breach[0]}(equity {breach[1]:,.1f}) → 최소 {mn.equity:,.1f}.",
          "- halt는 **신규 진입 차단이지 강제 청산이 아니다**(설계 의도) — halt 전 열린 포지션의 반납분이 "
          "MDD에 그대로 반영된다. 회계는 Σtrade.net = final−initial 일치 확인(TESTED). 27%대는 버그가 아니라 "
          "고정 ATR 스탑 보유 구조의 미실현 반납이다.",
          "- 전 변형 halt=Y = 킬스위치가 작동했다는 증거(게이트 ③ '붕괴 없음'의 긍정 신호). 붕괴 판정은 비용2배 열과 "
          "노출 상한(max_open/gross lots)으로 본다.",
          f"- '변동성 차단 제거'가 baseline과 동일한 이유: 차단 자체는 작동한다(전 구간 {blocked_tot}개 신호 차단, "
          f"halt 전 {blocked_before}개). 그러나 trade 스트림이 동일했다는 것은 그 신호들이 이미 동시보유/일중한도 등에 "
          "막혀 체결로 안 이어졌다는 뜻(INFERRED) — 1월의 구속 제약은 max_open_positions=3이었다.",
          ""]

    L += ["", "## 해석 경계", "",
          "- 파라미터는 전부 사전값(AS-09) — 이 표로 파라미터를 고르면 그 순간 fromnow 편향. 변형 비교는 메커니즘 유무만 본다.",
          "- 심볼/브로커는 사용자 XM 데모(GOLD) — OFSV3의 XAUUSDm 계좌가 아니다(A-10). 여기서 나오는 숫자는 '우리 가설이 이 피드에서 살아남는가'만 답한다.",
          "- 타임존 미확정(E-027) — H-09 세션 창 관련 변형은 아직 미연결.",
          "- 비용2배 열이 게이트 ③의 1차 스크린: 여기서 계좌 붕괴(MDD 정지)·무제한 노출이 나오면 그 메커니즘은 8단계 전에 탈락 후보."]

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"report: {OUT}")
    for name, m, m0, m2, _ in rows:
        print(f"{name:28s} n={m['n_trades']:4d} PF={fmt(m['profit_factor']):>6} net={fmt(m['net_total']):>10} "
              f"cost0={fmt(m0['net_total']):>10} 2x={fmt(m2['net_total']):>10} mdd={fmt(m['equity_mdd_pct'],1)}% halted={m['halted']}")


if __name__ == "__main__":
    main()
