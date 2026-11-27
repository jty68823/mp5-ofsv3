"""Phase 4 파이프라인 단위 테스트 — 네트워크 없이 합성 bi5로 검증 (TESTED)."""

import datetime as dt
import struct
import zlib

import pytest

from data.pipeline import (
    Tick, QualityReport, bi5_url, normalize, parse_bi5, run_pipeline,
    summarize_quality, to_candles,
)


def _bi5(ticks: list[tuple[int, float, float]]) -> bytes:
    raw = b"".join(struct.pack(">qff", ts, ask, bid) for ts, ask, bid in ticks)
    return zlib.compress(raw)


BASE = int(dt.datetime(2026, 1, 19, 0, 0, tzinfo=dt.timezone.utc).timestamp() * 1_000_000)
US = 1_000_000


def test_bi5_url_month_is_zero_based():
    url = bi5_url("XAUUSD", dt.date(2026, 1, 19))
    assert "/datafeed/XAUUSD/2026/00/ticks_2026-01-19.bi5" in url
    assert "/01/" not in url


def test_parse_bi5_roundtrip():
    raw = _bi5([(BASE, 4900.5, 4900.0), (BASE + 500 * US, 4901.25, 4900.75)])
    ticks = parse_bi5(raw)
    assert len(ticks) == 2
    assert ticks[0].bid == 4900.0 and ticks[0].ask == 4900.5
    assert ticks[0].mid == 4900.25 and ticks[0].spread == 0.5
    assert ticks[1].dt.minute == 8  # 00:08:20


def test_parse_bi5_uncompressed_fallback():
    raw = struct.pack(">qff", BASE, 10.5, 10.0)
    assert len(parse_bi5(raw)) == 1


def test_normalize_drops_invalid_and_duplicates():
    ticks = [
        Tick(BASE + 2 * US, 10, 9),          # 유효
        Tick(BASE, 0, 0),                    # 무효 (호가 0)
        Tick(BASE + 3 * US, 9, 10),          # 무효 (ask < bid)
        Tick(BASE + 2 * US, 10, 9),          # 중복 ts
    ]
    out, stats = normalize(ticks)
    assert [t.ts_us for t in out] == [BASE + 2 * US]
    assert stats == {"input": 4, "dropped_invalid": 2, "dropped_duplicate_ts": 1, "output": 1}


def test_to_candles_m15_boundaries_and_volume():
    # 00:00, 00:10, 00:20, 01:00 (UTC) — M15 봉 2개 (00:00봉 2틱, 00:15봉 1틱, 01:00봉 1틱)
    ticks = [
        Tick(BASE, 4901, 4900),
        Tick(BASE + 10 * 60 * US, 4911, 4910),
        Tick(BASE + 20 * 60 * US, 4896, 4895),
        Tick(BASE + 60 * 60 * US, 4951, 4950),
    ]
    candles = to_candles(ticks, 15)
    assert len(candles) == 3
    c0 = candles[0]
    assert c0.open_time == dt.datetime(2026, 1, 19, 0, 0, tzinfo=dt.timezone.utc)
    assert c0.open == 4900.5 and c0.close == 4910.5
    assert c0.high == 4910.5 and c0.low == 4900.5
    assert c0.tick_volume == 2
    assert candles[1].tick_volume == 1 and candles[1].open == 4895.5
    assert candles[2].open_time.hour == 1


def test_to_candles_empty():
    assert to_candles([], 15) == []


def _fake_fetch(ticks_by_day: dict[str, str]):
    def fetch(symbol, day, timeout=60.0):
        status = ticks_by_day.get(day.isoformat(), "missing")
        if status == "ok":
            day_base = BASE + (day.toordinal() - dt.date(2026, 1, 19).toordinal()) * 86400 * US
            return [Tick(day_base, 10.1, 10.0), Tick(day_base + 61 * 60 * US, 10.2, 10.0)], "ok"
        return [], status
    return fetch


def test_run_pipeline_classifies_days_and_counts_gaps():
    days = {
        "2026-01-19": "ok",
        "2026-01-20": "missing",
        "2026-01-21": "error:500",
        "2026-01-22": "ok",
    }
    _, candles, report = run_pipeline(
        "XAUUSD", dt.date(2026, 1, 19), dt.date(2026, 1, 22),
        timeframe_minutes=15, fetch=_fake_fetch(days),
    )
    assert report.days_requested == 4 and report.days_ok == 2
    assert report.days_missing == ["2026-01-20"]
    assert report.days_error == ["2026-01-21(error:500)"]
    assert report.ticks == 4
    # 간격: 일 내 61분×2 + 01-19 01:01→01-22 00:00 = 4259분 (결측일 2개 포함)
    assert report.max_gap_minutes == 4259.0 and report.gap_events == 3
    assert report.spread_mean == pytest.approx(0.15)  # 스프레드 0.1, 0.2 혼합
    assert len(candles) == 4  # 일별 00:00 / 01:01 봉 × 2일
    md = report.to_markdown()
    assert "오류일" in md and "2026-01-21" in md and "404일" in md


def test_quality_report_markdown_has_status_boundaries():
    r = QualityReport(symbol="XAUUSD", start=dt.date(2026, 1, 1), end=dt.date(2026, 1, 2))
    md = r.to_markdown()
    assert "TESTED" in md and "OBSERVED with source" in md
