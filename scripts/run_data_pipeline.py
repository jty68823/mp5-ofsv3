"""Phase 4 실행 스크립트 — config/research.yaml의 data: 섹션으로 파이프라인 구동.

산출물:
  data/raw/<SYMBOL>/ticks_<date>.bi5   원본 캐시 (gitignore, read-only 보존)
  data/processed/<SYMBOL>_M<tf>.csv    정규화 캔들
  research/data_quality_report.md      품질 리포트
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import pathlib
import sys
import time
import urllib.error
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.pipeline import bi5_url, parse_bi5, run_pipeline  # noqa: E402


def make_cached_fetch(raw_dir: pathlib.Path, polite_delay: float = 1.5, retries: int = 3):
    """재시도/백오프 포함 fetch — Dukascopy는 연속 요청 시 429로 제한한다(관측됨).

    404는 재시도 없이 missing(결측 후보)로 확정하고, 429/네트워크 오류는 백오프 후
    재시도한다. 재시도 소진 시 error로 기록한다(결측과 구분 유지).
    """

    def fetch(symbol: str, day: dt.date, timeout: float = 60.0):
        cache = raw_dir / symbol / f"ticks_{day.isoformat()}.bi5"
        if cache.exists():
            raw = cache.read_bytes()
        else:
            url = bi5_url(symbol, day)
            raw = None
            last_err = "error:unknown"
            for attempt in range(retries):
                try:
                    with urllib.request.urlopen(url, timeout=timeout) as resp:
                        raw = resp.read()
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        return [], "missing"
                    last_err = f"error:{e.code}"
                    time.sleep(30.0 if e.code == 429 else 5.0 * (attempt + 1))
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    last_err = f"error:{e}"
                    time.sleep(5.0 * (attempt + 1))
            if raw is None:
                return [], last_err
            if raw:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(raw)
            time.sleep(polite_delay)
        if not raw:
            return [], "empty"
        ticks = parse_bi5(raw)
        return ticks, ("ok" if ticks else "empty")

    return fetch


def main() -> None:
    ap = argparse.ArgumentParser(description="Dukascopy tick → 캔들 파이프라인")
    ap.add_argument("--start", help="YYYY-MM-DD (기본: config data.start)")
    ap.add_argument("--end", help="YYYY-MM-DD (기본: config data.end)")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config" / "research.yaml").read_text(encoding="utf-8"))
    d = cfg["data"]
    tf_min = int(cfg["instrument"]["timeframe"].lstrip("M"))
    start = dt.date.fromisoformat(args.start or d["start"])
    end = dt.date.fromisoformat(args.end or d["end"])
    symbol = d["symbol"]

    _, candles, report = run_pipeline(
        symbol, start, end, timeframe_minutes=tf_min,
        fetch=make_cached_fetch(ROOT / d["raw_dir"]),
    )

    out_dir = ROOT / d["processed_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{symbol}_M{tf_min}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["open_time_utc", "open", "high", "low", "close", "tick_volume", "avg_spread"])
        for c in candles:
            w.writerow([c.open_time.isoformat(), f"{c.open:.5f}", f"{c.high:.5f}",
                        f"{c.low:.5f}", f"{c.close:.5f}", c.tick_volume, f"{c.avg_spread:.5f}"])

    report_path = ROOT / "research" / "data_quality_report.md"
    report_path.write_text(report.to_markdown(), encoding="utf-8")
    print(f"ticks={report.ticks:,} candles={len(candles)} → {csv_path}")
    print(f"quality → {report_path}")


if __name__ == "__main__":
    main()
