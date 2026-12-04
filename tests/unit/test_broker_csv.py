"""MT5 ExportHistory.mq5 CSV 로더 테스트 (TESTED) — 합성 CSV 사용."""

import datetime as dt

from data.pipeline import candle_gaps, load_broker_csv

SAMPLE = """#meta_version,1
#symbol,XAUUSDm
#timeframe,PERIOD_M15
#digits,2
#point,0.01000000
#contract_size,100.00
#swap_long,-3.5000
#swap_short,-5.1000
#swap_mode,ENUM_SYMBOL_SWAP_MODE_CURRENCY_SYMBOL
#spread_floating,true
#exported_bars,3
#note,times are BROKER SERVER time (timezone not asserted)
time,open,high,low,close,tick_volume,spread_points
2026.01.19 00:00:00,4900.50,4905.25,4899.00,4903.75,142,35
2026.01.19 00:15:00,4903.75,4910.00,4903.00,4908.10,180,38
2026.01.19 01:00:00,4908.10,4909.00,4900.00,4901.50,95,40
"""


def write_sample(tmp_path):
    p = tmp_path / "ofsv3_export_XAUUSDm_M15.csv"
    p.write_text(SAMPLE, encoding="utf-8")
    return p


def test_meta_parsed(tmp_path):
    meta, _ = load_broker_csv(write_sample(tmp_path))
    assert meta["symbol"] == "XAUUSDm"
    assert meta["digits"] == "2"
    assert meta["exported_bars"] == "3"
    assert "BROKER SERVER" in meta["note"]


def test_candles_parsed_naive_server_time(tmp_path):
    _, candles = load_broker_csv(write_sample(tmp_path))
    assert len(candles) == 3
    c = candles[0]
    assert c.open_time == dt.datetime(2026, 1, 19, 0, 0)  # naive — 서버시간 그대로
    assert c.open_time.tzinfo is None
    assert (c.open, c.high, c.low, c.close) == (4900.50, 4905.25, 4899.00, 4903.75)
    assert c.tick_volume == 142 and c.avg_spread == 35.0


def test_utf16le_file_supported(tmp_path):
    # MT5 FILE_CSV는 UTF-16LE(BOM)로 쓴다 — 실제 내보내기에서 관측됨
    p = tmp_path / "utf16.csv"
    p.write_bytes(SAMPLE.encode("utf-16"))  # utf-16 인코딩이 BOM(FF FE)을 붙임
    meta, candles = load_broker_csv(p)
    assert meta["symbol"] == "XAUUSDm"
    assert len(candles) == 3


def test_candle_gaps_detects_missing_bars(tmp_path):
    _, candles = load_broker_csv(write_sample(tmp_path))
    gaps = candle_gaps(candles, 15)
    assert len(gaps) == 1
    a, b, delta = gaps[0]
    assert a == dt.datetime(2026, 1, 19, 0, 15)
    assert b == dt.datetime(2026, 1, 19, 1, 0)
    assert delta == dt.timedelta(minutes=45)  # 30분 결손


def test_candle_gaps_clean_series():
    from data.pipeline import Candle
    t0 = dt.datetime(2026, 1, 19, 0, 0)
    candles = [Candle(open_time=t0 + dt.timedelta(minutes=15 * i),
                      open=1, high=2, low=0.5, close=1.5, tick_volume=1, avg_spread=0.3)
               for i in range(5)]
    assert candle_gaps(candles, 15) == []


def test_processed_csv_with_iso_date(tmp_path):
    path = tmp_path / "GOLD_M15.csv"
    path.write_text(
        "open_time,open,high,low,close,tick_volume,avg_spread_points\n"
        "2026-01-02 08:00:00,4380.64,4380.90,4373.73,4375.03,2179,30.0\n",
        encoding="utf-8",
    )
    meta, candles = load_broker_csv(path)
    assert meta == {}
    assert candles[0].open_time == dt.datetime(2026, 1, 2, 8)
    assert candles[0].avg_spread == 30.0
