#!/usr/bin/env python3
"""Summarize one Phase 9 virtual trading run from its MT5 UTF-8 CSV."""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path


TIME_FORMAT = "%Y.%m.%d %H:%M:%S"
MINIMUM_DAYS = 28
MINIMUM_CLOSED = 30
MINIMUM_PF = 1.15
MAXIMUM_TOP5_PCT = 60.0


class PaperTradingReporter:
    def __init__(self, log_path: Path):
        self.log_path = log_path
        self.events = []
        self.errors: list[str] = []

    def load_logs(self) -> None:
        self.events.clear()
        self.errors.clear()
        with self.log_path.open(encoding="utf-8-sig", newline="") as stream:
            for line, row in enumerate(csv.DictReader(stream), start=2):
                if row.get("event_type") == "TEXT":
                    continue
                try:
                    required = ("event_type", "symbol", "direction", "profile", "currency", "mode")
                    if not all(row[key] for key in required):
                        raise ValueError("empty required field")
                    event = {key: row[key] for key in required}
                    event["time"] = datetime.strptime(row["timestamp"], TIME_FORMAT)
                    event["ticket"] = int(row["order_id"])
                    event["magic"] = int(row["magic"])
                    for key in ("price", "volume", "profit", "swap", "commission", "equity",
                                "quote_price", "spread_points"):
                        value = float(row[key])
                        if not math.isfinite(value):
                            raise ValueError(f"nonfinite {key}")
                        event[key] = value
                    if event["volume"] < 0 or event["commission"] < 0 or event["spread_points"] < 0:
                        raise ValueError("negative volume, commission or spread")
                except (KeyError, ValueError, TypeError) as exc:
                    self.errors.append(f"행 {line}: {exc}")
                    continue
                self.events.append(event)
        if any(b["time"] < a["time"] for a, b in zip(self.events, self.events[1:])):
            self.errors.append("이벤트 시각이 역순입니다.")
        if len({tuple(e[k] for k in ("symbol", "magic", "profile", "currency", "mode"))
                for e in self.events}) > 1:
            self.errors.append("한 파일에 여러 실행 설정이 들어 있습니다.")

    def compute_metrics(self) -> dict:
        by_kind = defaultdict(list)
        for event in self.events:
            by_kind[event["event_type"]].append(event)

        signals = {}
        positions = {}
        exits = defaultdict(list)
        integrity = list(self.errors)
        for event in self.events:
            ticket = event["ticket"]
            kind = event["event_type"]
            if kind == "EVT_SIGNAL":
                if ticket <= 0 or ticket in signals:
                    integrity.append(f"중복 또는 잘못된 신호 ID {ticket}")
                signals[ticket] = event
            elif kind == "EVT_FILL":
                signal = signals.get(ticket)
                if (ticket in positions or signal is None or event["volume"] <= 0 or
                        event["direction"] not in {"BUY", "SELL"} or
                        signal["direction"] != event["direction"]):
                    integrity.append(f"신호와 연결되지 않거나 중복된 진입 {ticket}")
                    continue
                positions[ticket] = event
            elif kind == "EVT_EXIT":
                if (ticket not in positions or event["volume"] <= 0 or
                        positions[ticket]["direction"] != event["direction"]):
                    integrity.append(f"진입과 연결되지 않은 청산 {ticket}")
                    continue
                exits[ticket].append(event)

        completed = []
        all_exits = []
        for ticket, entry in positions.items():
            legs = exits[ticket]
            volume = sum(leg["volume"] for leg in legs)
            if volume > entry["volume"] + 1e-8:
                integrity.append(f"진입량을 초과한 청산 {ticket}")
                continue
            all_exits.extend(legs)
            if math.isclose(volume, entry["volume"], rel_tol=0, abs_tol=1e-8):
                completed.append(sum(leg["profit"] + leg["swap"] - leg["commission"] for leg in legs))

        gross_profit = sum(pnl for pnl in completed if pnl > 0)
        gross_loss = -sum(pnl for pnl in completed if pnl < 0)
        net = sum(completed)
        start = by_kind["EVT_START"]
        end = by_kind["EVT_END"]
        if (len(start) != 1 or len(end) > 1 or
                (start and self.events[0] != start[0]) or (end and self.events[-1] != end[0])):
            integrity.append("실행 시작·종료 이벤트 구조가 맞지 않습니다.")
        elapsed = (self.events[-1]["time"] - start[0]["time"]).total_seconds() / 86400 if start else 0
        equity = [e["equity"] for e in self.events if e["event_type"] in
                  {"EVT_START", "EVT_DAILY", "EVT_FILL", "EVT_EXIT", "EVT_RISK_BLOCK", "EVT_END"}]
        peak = drawdown = 0.0
        for value in equity:
            peak = max(peak, value)
            if peak > 0:
                drawdown = max(drawdown, (peak - value) / peak * 100)

        entry_slippage = [abs(p["price"] - p["quote_price"]) for p in positions.values() if p["quote_price"] > 0]
        exit_slippage = [abs(e["price"] - e["quote_price"]) for e in all_exits if e["quote_price"] > 0]
        delays = [(p["time"] - signals[ticket]["time"]).total_seconds() for ticket, p in positions.items()]
        spread = [e["spread_points"] for e in by_kind["EVT_DAILY"]]
        return {
            "mode": start[0]["mode"] if start else "unknown",
            "profile": start[0]["profile"] if start else "unknown",
            "currency": start[0]["currency"] if start else "unknown",
            "period_days": elapsed,
            "total_trades": len(completed),
            "open_positions": len(positions) - len(completed),
            "signals": len(signals),
            "fills": len(positions),
            "risk_blocks": len(by_kind["EVT_RISK_BLOCK"]),
            "engine_errors": len(by_kind["EVT_ERROR"]),
            "integrity_errors": len(integrity),
            "error_details": integrity,
            "net_profit": net,
            "profit_factor": gross_profit / gross_loss if gross_loss > 0 else None,
            "expectancy_per_trade": net / len(completed) if completed else None,
            "top5_concentration_pct": 100 * sum(sorted(completed, reverse=True)[:5]) / net if net > 0 else None,
            "max_logged_drawdown_pct": drawdown if equity else None,
            "avg_entry_slippage_price": statistics.mean(entry_slippage) if entry_slippage else None,
            "avg_exit_slippage_price": statistics.mean(exit_slippage) if exit_slippage else None,
            "avg_entry_delay_seconds": statistics.mean(delays) if delays else None,
            "avg_bar_spread_points": statistics.mean(spread) if spread else None,
            "total_posted_swap": sum(e["swap"] for e in by_kind["EVT_SWAP"]),
            "total_paid_commission": sum(e["commission"] for e in positions.values()),
        }

    def render(self) -> str:
        self.load_logs()
        metrics = self.compute_metrics()
        issues = []
        if metrics["mode"] != "paper":
            issues.append("실시간 paper 실행 로그가 필요합니다.")
        if metrics["profile"] != "phase8g_g2":
            issues.append("사전등록 전략은 Phase 8g G2입니다. 이 로그의 프로필과 다릅니다.")
        if metrics["period_days"] < MINIMUM_DAYS or metrics["total_trades"] < MINIMUM_CLOSED:
            issues.append("최소 4주(28일)와 완전 청산 포지션 30개가 필요합니다.")
        if metrics["integrity_errors"] or metrics["engine_errors"]:
            issues.append("로그 누락·중복 또는 엔진 오류가 있습니다.")

        if metrics["profit_factor"] is None:
            issues.append("손실 표본이 없어 유한한 PF를 계산할 수 없습니다.")
        elif metrics["profit_factor"] < MINIMUM_PF:
            issues.append("PF가 1.15 미만입니다.")
        top5 = metrics["top5_concentration_pct"]
        if top5 is None or top5 > MAXIMUM_TOP5_PCT:
            issues.append("Top5 집중도가 미계산 상태이거나 60%를 넘습니다.")
        expectancy = metrics["expectancy_per_trade"]
        if metrics["currency"] != "USD":
            issues.append("기대값 기준은 USD입니다. 계좌 통화가 달라 환산 대조가 필요합니다.")
        elif expectancy is None or expectancy < 1.50:
            issues.append("USD 포지션당 기대값이 1.50 미만이거나 미계산 상태입니다.")

        lines = ["# Phase 9 가상 거래 보고서", "", f"로그 파일 · {self.log_path.name}", "",
                 "| 지표 | 값 |", "|---|---|"]
        for key, value in metrics.items():
            if key == "error_details":
                continue
            formatted = f"{value:.4g}" if isinstance(value, float) else str(value)
            lines.append(f"| {key} | {formatted if value is not None else '미측정'} |")
        lines += ["", "## 게이트 ④ 판정", "", "**미확정**",
                  "", "같은 기간·전략·통화의 백테스트와 이벤트별 원인을 대조해야 합니다. "
                  "현재 슬리피지와 지연은 EA의 가상 체결 모형에서 기록한 값입니다.", ""]
        lines += [f"- {issue}" for issue in issues + metrics["error_details"]]
        return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 9 가상 거래 CSV 보고서")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--log-file", type=Path, help="한 번의 EA 실행에서 생성한 paper CSV")
    source.add_argument("--log-dir", type=Path, help="paper CSV가 한 개 들어 있는 폴더")
    parser.add_argument("--output", type=Path, default=Path("research/phase9_paper_trading.md"))
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    path = args.log_file
    if args.log_dir is not None:
        files = sorted(args.log_dir.glob("paper_*.csv"))
        if len(files) != 1:
            parser.error("폴더에 paper CSV가 정확히 하나 필요합니다. --log-file로 실행을 선택할 수 있습니다.")
        path = files[0]

    try:
        report = PaperTradingReporter(path).render()
    except (OSError, UnicodeError, csv.Error) as exc:
        parser.error(str(exc))
    if args.summary_only:
        print(report, end="")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
        print(f"Report saved to {args.output}")


if __name__ == "__main__":
    main()
