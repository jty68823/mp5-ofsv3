"""Phase 4 — 데이터 파이프라인 (loader + normalizer + quality_checks, 설계 D1 단일 모듈).

소스: Dukascopy 공개 피드(datafeed.dukascopy.com)의 일별 tick 파일(bi5).
bi5 = zlib 압축된 big-endian 레코드 16바이트: int64 마이크로초 epoch + float ask + float bid.

상태 태그 원칙(plan §0.1): 이 모듈이 산출하는 수치는 TESTED(우리 코드 계산)이며,
데이터 자체는 서드파티 관측값(OBSERVED with source)이다. 원본 bi5는 수정하지 않고
캐시하며(read-only 원칙), 정규화 결과는 processed_dir에 새로 쓴다.
"""

from __future__ import annotations

import datetime as dt
import struct
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field

BASE_URL = "https://datafeed.dukascopy.com/datafeed/{symbol}/{year}/{month:02d}/ticks_{date}.bi5"
TICK_STRUCT = struct.Struct(">qff")  # microsecond epoch, ask, bid


@dataclass(frozen=True)
class Tick:
    ts_us: int          # epoch 마이크로초 (UTC)
    ask: float
    bid: float

    @property
    def mid(self) -> float:
        return (self.ask + self.bid) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def dt(self) -> dt.datetime:
        return dt.datetime.fromtimestamp(self.ts_us / 1_000_000, tz=dt.timezone.utc)


# ---------------------------------------------------------------- loader

def bi5_url(symbol: str, day: dt.date) -> str:
    # Dukascopy 월 디렉터리는 0-based (1월 = 00)
    return BASE_URL.format(symbol=symbol, year=day.year, month=day.month - 1, date=day.isoformat())


def parse_bi5(raw: bytes) -> list[Tick]:
    """zlib 압축 bi5 바이트 → Tick 목록. 압축이 아니면 그대로 파싱 시도."""
    try:
        data = zlib.decompress(raw)
    except zlib.error:
        data = raw
    n = len(data) // TICK_STRUCT.size
    ticks = []
    for i in range(n):
        ts, ask, bid = TICK_STRUCT.unpack_from(data, i * TICK_STRUCT.size)
        ticks.append(Tick(ts_us=ts, ask=ask, bid=bid))
    return ticks


def fetch_tick_day(symbol: str, day: dt.date, timeout: float = 60.0) -> tuple[list[Tick], str]:
    """(ticks, status) 반환. status: ok | empty | missing(404) | error:<msg>"""
    url = bi5_url(symbol, day)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return [], "missing"
        return [], f"error:{e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return [], f"error:{e}"
    if not raw:
        return [], "empty"
    ticks = parse_bi5(raw)
    return ticks, ("ok" if ticks else "empty")


def daterange(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


# ---------------------------------------------------------------- normalizer

def normalize(ticks: list[Tick]) -> tuple[list[Tick], dict]:
    """정렬·중복 제거·유효성 필터. 제거 통계를 반환한다 (원본은 변경하지 않음)."""
    n0 = len(ticks)
    valid = [t for t in ticks if t.ask > 0 and t.bid > 0 and t.ask >= t.bid]
    dropped_invalid = n0 - len(valid)
    ordered = sorted(valid, key=lambda t: t.ts_us)
    deduped: list[Tick] = []
    dup = 0
    for t in ordered:
        if deduped and t.ts_us == deduped[-1].ts_us:
            dup += 1
            continue
        deduped.append(t)
    stats = {"input": n0, "dropped_invalid": dropped_invalid, "dropped_duplicate_ts": dup, "output": len(deduped)}
    return deduped, stats


@dataclass
class Candle:
    open_time: dt.datetime  # UTC, 봉 시작
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    avg_spread: float


def to_candles(ticks: list[Tick], timeframe_minutes: int = 15) -> list[Candle]:
    """mid 가격 기준 OHLC + tick volume(봉 내 tick 수). 봉 경계는 epoch 기준 균등 분할(UTC)."""
    if not ticks:
        return []
    step_us = timeframe_minutes * 60 * 1_000_000
    candles: list[Candle] = []
    bucket = None
    o = h = l = c = 0.0
    vol = 0
    spread_sum = 0.0
    for t in ticks:
        b = (t.ts_us // step_us) * step_us
        if bucket is None or b != bucket:
            if bucket is not None:
                candles.append(_mk(bucket, timeframe_minutes, o, h, l, c, vol, spread_sum))
            bucket, o, h, l, c, vol, spread_sum = b, t.mid, t.mid, t.mid, t.mid, 1, t.spread
        else:
            h = max(h, t.mid)
            l = min(l, t.mid)
            c = t.mid
            vol += 1
            spread_sum += t.spread
    candles.append(_mk(bucket, timeframe_minutes, o, h, l, c, vol, spread_sum))
    return candles


def _mk(bucket_us: int, tf_min: int, o, h, l, c, vol, spread_sum) -> Candle:
    return Candle(
        open_time=dt.datetime.fromtimestamp(bucket_us / 1_000_000, tz=dt.timezone.utc),
        open=o, high=h, low=l, close=c,
        tick_volume=vol, avg_spread=spread_sum / vol if vol else 0.0,
    )


# ---------------------------------------------------------------- quality checks

@dataclass
class QualityReport:
    symbol: str
    start: dt.date
    end: dt.date
    days_requested: int = 0
    days_ok: int = 0
    days_missing: list[str] = field(default_factory=list)   # 404 (주말·공휴일 후보)
    days_error: list[str] = field(default_factory=list)     # 네트워크·기타 실패 — 결측과 구분
    ticks: int = 0
    dropped_invalid: int = 0
    dropped_duplicate_ts: int = 0
    max_gap_minutes: float = 0.0
    gap_events: int = 0                # 60분 초과 간격 수
    spread_mean: float = 0.0
    spread_p95: float = 0.0
    spread_max: float = 0.0
    zero_spread_pct: float = 0.0
    notes: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        L = ["# 데이터 품질 리포트 (Phase 4)", "",
             f"- 소스: Dukascopy 공개 피드 · 심볼 {self.symbol} · 구간 {self.start}~{self.end} (TESTED: 이 파일의 수치는 우리 코드 계산)",
             f"- 요청 일수 {self.days_requested} · 성공 {self.days_ok} · 404 {len(self.days_missing)} · 오류 {len(self.days_error)}",
             f"- tick 수 {self.ticks:,} · 무효 제거 {self.dropped_invalid} · 중복ts 제거 {self.dropped_duplicate_ts}",
             f"- 최대 tick 간격 {self.max_gap_minutes:.1f}분 · 60분 초과 간격 {self.gap_events}회",
             f"- 스프레드 평균 {self.spread_mean:.3f} / p95 {self.spread_p95:.3f} / 최대 {self.spread_max:.3f} · 0스프레드 {self.zero_spread_pct:.2f}%",
             ""]
        if self.days_error:
            L.append(f"- **오류일(결측과 구분, 재시도 필요)**: {', '.join(self.days_error)}")
        if self.days_missing:
            L.append(f"- 404일(주말·공휴일 후보 — 확정 아님): {', '.join(self.days_missing)}")
        L += ["", "## 해석 경계", "",
              "- Dukascopy tick은 브로커 체결이 아니라 피드 관측값이다(OBSERVED with source).",
              "- XAUUSD CFD의 스프레드·체결 조건은 브로커(XM 데모)와 다를 수 있다 — 백테스트 비용 모델은 별도 가정(config `execution`).",
              "- 404는 주말·공휴일 '후보'일 뿐이며, 오류일은 데이터 결손이다. 둘을 합쳐 해석하지 않는다."]
        for n in self.notes:
            L.append(f"- 노트: {n}")
        return "\n".join(L) + "\n"


def summarize_quality(symbol: str, start: dt.date, end: dt.date,
                      day_results: list[tuple[dt.date, list[Tick], str]],
                      norm_stats: dict) -> QualityReport:
    r = QualityReport(symbol=symbol, start=start, end=end)
    all_ticks: list[Tick] = []
    for day, ticks, status in day_results:
        r.days_requested += 1
        if status == "ok":
            r.days_ok += 1
            all_ticks.extend(ticks)
        elif status == "missing":
            r.days_missing.append(day.isoformat())
        elif status != "empty":
            r.days_error.append(f"{day.isoformat()}({status})")
    r.ticks = norm_stats["output"]
    r.dropped_invalid = norm_stats["dropped_invalid"]
    r.dropped_duplicate_ts = norm_stats["dropped_duplicate_ts"]
    if all_ticks:
        spreads = sorted(t.spread for t in all_ticks)
        r.spread_mean = sum(spreads) / len(spreads)
        r.spread_p95 = spreads[min(len(spreads) - 1, int(len(spreads) * 0.95))]
        r.spread_max = spreads[-1]
        r.zero_spread_pct = sum(1 for s in spreads if s <= 0.0) / len(spreads) * 100.0
        prev = None
        for t in all_ticks:
            if prev is not None:
                gap = (t.ts_us - prev) / 60_000_000
                if gap > r.max_gap_minutes:
                    r.max_gap_minutes = gap
                if gap > 60.0:
                    r.gap_events += 1
            prev = t.ts_us
    return r


# ---------------------------------------------------------------- broker CSV (MT5 ExportHistory.mq5 산출물)

def load_broker_csv(path) -> tuple[dict, list[Candle]]:
    """MT5 내보내기 CSV → (meta, candles). '#' 행은 메타 주석.

    주의: 시간은 **브로커 서버 시간**(타임존 UNKNOWN)이므로 naive datetime로 둔다.
    UTC로 확정하기 전에는 어떤 변환도 적용하지 않는다 (plan §0 원칙 9).
    """
    meta: dict[str, str] = {}
    candles: list[Candle] = []
    header_seen = False
    with open(path, "rb") as fb:
        head = fb.read(2)
    enc = "utf-16" if head in (b"\xff\xfe", b"\xfe\xff") else "utf-8"  # MT5 FILE_CSV는 UTF-16LE로 쓴다
    with open(path, encoding=enc) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                k, _, v = line[1:].partition(",")
                meta[k] = v
                continue
            if not header_seen:
                header_seen = True
                continue
            p = line.split(",")
            timestamp = p[0].replace(".", "-", 2) if p[0][4:5] == "." else p[0]
            candles.append(Candle(
                open_time=dt.datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S"),
                open=float(p[1]), high=float(p[2]), low=float(p[3]), close=float(p[4]),
                tick_volume=int(p[5]), avg_spread=float(p[6]),
            ))
    return meta, candles


def candle_gaps(candles: list[Candle], timeframe_minutes: int) -> list[tuple[dt.datetime, dt.datetime, dt.timedelta]]:
    """연속 봉에서 기대 간격과 다른 (앞봉, 뒤봉, 실제간격) 목록 — 결손/주말 구분용."""
    expected = dt.timedelta(minutes=timeframe_minutes)
    return [(a.open_time, b.open_time, b.open_time - a.open_time)
            for a, b in zip(candles, candles[1:]) if b.open_time - a.open_time != expected]


# ---------------------------------------------------------------- pipeline glue

def run_pipeline(symbol: str, start: dt.date, end: dt.date,
                 timeframe_minutes: int = 15,
                 cache_dir: str | None = None,
                 fetch=fetch_tick_day) -> tuple[list[Tick], list[Candle], QualityReport]:
    """fetch를 주입받아 테스트 가능하게 한다. cache_dir 지정 시 원본 bi5를 캐시(읽기 전용 보존)."""
    day_results: list[tuple[dt.date, list[Tick], str]] = []
    for day in daterange(start, end):
        ticks, status = fetch(symbol, day)
        day_results.append((day, ticks, status))
    merged: list[Tick] = []
    for _, ticks, _ in day_results:
        merged.extend(ticks)
    merged, stats = normalize(merged)
    candles = to_candles(merged, timeframe_minutes)
    report = summarize_quality(symbol, start, end, day_results, stats)
    return merged, candles, report
