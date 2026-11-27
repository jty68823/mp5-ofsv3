"""Phase 5 — 백테스트 지표 (analytics 패키지의 metrics 모듈).

performance.py(Phase 2, 주장 회계감사용 TWRR/XIRR)와 역할이 다르다:
이 모듈은 **우리 백테스트 결과**의 통과 게이트 지표를 계산한다 (TESTED 태그).
gate ②의 "극소수 거래 집중 없음"은 top-5 순익 기여 비율로 보고한다(문턱 임의설정 금지 — 수치만).
"""

from __future__ import annotations

import math

from backtest.engine import BacktestResult, Trade


def summarize(res: BacktestResult, bars_per_year: float | None = None) -> dict:
    trades = res.trades
    nets = [t.net for t in trades]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n <= 0]
    gross_profit = sum(wins)
    gross_loss = -sum(losses)  # 양수

    pf = (gross_profit / gross_loss) if gross_loss > 0 else (math.inf if gross_profit > 0 else math.nan)
    expectancy = (sum(nets) / len(nets)) if nets else math.nan

    # 집중도: 순익 기여 상위 5거래 비율 (net>0 거래가 없으면 nan)
    top5_share = math.nan
    if nets:
        total_net = sum(nets)
        top5 = sum(sorted(nets, reverse=True)[:5])
        if total_net > 0:
            top5_share = top5 / total_net

    # equity MDD (mark-to-liquidation equity 기준)
    mdd_pct = 0.0
    peak = None
    for m in res.marks:
        peak = m.equity if peak is None else max(peak, m.equity)
        if peak > 0:
            mdd_pct = max(mdd_pct, (peak - m.equity) / peak * 100.0)

    # Sharpe: 마크(봉) 간 equity 수익률. bars_per_year 미주장 시 per-bar만.
    eq = [m.equity for m in res.marks]
    rets = [(b - a) / a for a, b in zip(eq, eq[1:]) if a > 0]
    sharpe_bar = math.nan
    sharpe_ann = math.nan
    if len(rets) >= 2:
        mu = sum(rets) / len(rets)
        var = sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)
        sd = math.sqrt(var)
        if sd > 0:
            sharpe_bar = mu / sd
            if bars_per_year:
                sharpe_ann = sharpe_bar * math.sqrt(bars_per_year)

    return {
        "n_trades": len(trades),
        "win_rate": len(wins) / len(nets) if nets else math.nan,
        "net_total": sum(nets),
        "expectancy_net": expectancy,
        "profit_factor": pf,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "top5_net_share": top5_share,
        "equity_mdd_pct": mdd_pct,
        "max_open_lots": max((m.open_lots for m in res.marks), default=0.0),
        "swap_total": sum(t.swap_total for t in trades),
        "commission_total": sum(t.commission for t in trades),
        "sharpe_per_bar": sharpe_bar,
        "sharpe_annualized": sharpe_ann,
        "final_balance": res.final_balance,
        "return_pct": (res.final_balance / res.initial_balance - 1) * 100.0 if res.initial_balance else math.nan,
        "halted": any(e.startswith("MDD") for e in res.events),
        "n_events": len(res.events),
    }


def monthly_table(res: BacktestResult) -> dict[str, float]:
    """월별 수익률: 월 첫 마크 equity → 월 마지막 마크 equity (마크 = 봉 close)."""
    first: dict[str, float] = {}
    last: dict[str, float] = {}
    for m in res.marks:
        ym = m.time.strftime("%Y-%m")
        first.setdefault(ym, m.equity)
        last[ym] = m.equity
    return {ym: (last[ym] / first[ym] - 1) * 100.0 for ym in first if first[ym] > 0}


def trade_rows(trades: list[Trade]) -> list[dict]:
    """trade log 직렬화용 (리포트/CSV)."""
    return [{
        "entry_time": t.entry_time, "exit_time": t.exit_time,
        "direction": "LONG" if t.direction > 0 else "SHORT", "lots": t.lots,
        "entry_fill": t.entry_fill, "exit_fill": t.exit_fill,
        "price_pnl": t.price_pnl, "swap": t.swap_total, "commission": t.commission,
        "net": t.net, "exit_reason": t.exit_reason, "tag": t.entry_tag,
    } for t in trades]
