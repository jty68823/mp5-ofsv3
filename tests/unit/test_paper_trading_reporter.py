import csv
from datetime import datetime, timedelta

from paper_trading_reporter import PaperTradingReporter, TIME_FORMAT


def write_log(tmp_path, events):
    path = tmp_path / "paper_test.csv"
    start = datetime(2026, 11, 1, 10)
    required = {
        "timestamp": start.strftime(TIME_FORMAT),
        "symbol": "GOLD",
        "magic": 1,
        "order_id": 0,
        "direction": "BUY",
        "price": 101,
        "volume": 0,
        "profit": 0,
        "swap": 0,
        "commission": 0,
        "equity": 10_000,
        "quote_price": 100.9,
        "spread_points": 40,
        "profile": "phase8h_relaxed_trend",
        "currency": "USD",
        "mode": "paper",
    }
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, ["event_type", *required])
        writer.writeheader()
        for minute, kind, overrides in events:
            row = required | {"event_type": kind, "timestamp": (start + timedelta(minutes=minute)).strftime(TIME_FORMAT)}
            writer.writerow(row | overrides)
    return PaperTradingReporter(path)


def test_partial_exit_cost_is_counted_once_and_only_closed_positions_count(tmp_path):
    report = write_log(tmp_path, [
        (0, "EVT_START", {}),
        (1, "EVT_SIGNAL", {"order_id": 1}),
        (1, "EVT_FILL", {"order_id": 1, "volume": 0.03, "commission": 0.15}),
        (2, "EVT_EXIT", {"order_id": 1, "volume": 0.01, "profit": 2, "commission": 0.05}),
        (3, "EVT_EXIT", {"order_id": 1, "volume": 0.02, "profit": 1, "swap": -0.25, "commission": 0.10}),
        (4, "EVT_SIGNAL", {"order_id": 2}),
        (4, "EVT_FILL", {"order_id": 2, "volume": 0.03}),
        (5, "EVT_EXIT", {"order_id": 2, "volume": 0.01, "profit": -1}),
    ])
    report.load_logs()
    metrics = report.compute_metrics()
    assert metrics["total_trades"] == 1
    assert metrics["open_positions"] == 1
    assert metrics["net_profit"] == 2.6
    assert metrics["profit_factor"] is None
    assert metrics["integrity_errors"] == 0
    report.load_logs()
    assert report.compute_metrics() == metrics


def test_unmatched_exit_only_log_never_passes_gate(tmp_path):
    report = write_log(tmp_path, [(0, "EVT_START", {})] + [
        (i, "EVT_EXIT", {"order_id": i + 1, "volume": 0.01, "profit": 2}) for i in range(30)
    ])
    result = report.render()
    assert "**미확정**" in result
    assert "최소 4주(28일)와 완전 청산 포지션 30개" in result
    metrics = report.compute_metrics()
    assert metrics["total_trades"] == 0
    assert metrics["integrity_errors"] == 30


def test_overclosed_ticket_cannot_count_as_trade(tmp_path):
    report = write_log(tmp_path, [
        (0, "EVT_START", {}),
        (1, "EVT_SIGNAL", {"order_id": 4}),
        (1, "EVT_FILL", {"order_id": 4, "volume": 0.02}),
        (2, "EVT_EXIT", {"order_id": 4, "volume": 0.03}),
    ])
    report.load_logs()
    metrics = report.compute_metrics()
    assert metrics["total_trades"] == 0
    assert metrics["integrity_errors"] == 1


def test_long_run_with_good_metrics_still_requires_matched_profile_and_benchmark(tmp_path):
    events = [(0, "EVT_START", {})]
    for ticket in range(1, 31):
        minute = ticket * 24 * 60
        events.extend([
            (minute, "EVT_SIGNAL", {"order_id": ticket}),
            (minute, "EVT_FILL", {"order_id": ticket, "volume": 0.01}),
            (minute + 1, "EVT_EXIT", {
                "order_id": ticket, "volume": 0.01, "profit": -2 if ticket % 5 == 0 else 5,
            }),
        ])
    report = write_log(tmp_path, events)
    result = report.render()
    assert report.compute_metrics()["total_trades"] == 30
    assert "사전등록 전략은 Phase 8g G2" in result
    assert "**미확정**" in result
