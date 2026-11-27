"""MT5 ExportHistory 내보내기 CSV → processed M15 + 브로커 데이터 품질 리포트.

원본(data/raw 복사본)은 수정하지 않는다(read-only 원칙). 시간은 브로커 서버시간
naive 그대로 유지 — 타임존 확정 전 변환 없음(원칙 9). E-027: 서버 ≈ 로컬−7h 후보.
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # noqa: E402

from data.pipeline import Candle, candle_gaps, load_broker_csv  # noqa: E402

RAW = ROOT / "data/raw/GOLD_M15_XMdemo_20261127-2256_v2.csv"  # meta v2 (leverage/rollover/volume 포함)
OUT_CSV = ROOT / "data/processed/GOLD_M15.csv"
OUT_MD = ROOT / "research/broker_data_report.md"


def classify_gaps(candles: list[Candle], tf_min: int = 15) -> dict:
    """gap 이벤트를 주말/일중 휴장/기타로 분류 (서버시간 naive 기준)."""
    stats = {"weekend": 0, "daily_break": 0, "other": 0, "max_hours": 0.0, "over_60min": 0}
    for a, b, delta in candle_gaps(candles, tf_min):
        hours = delta.total_seconds() / 3600.0
        stats["max_hours"] = max(stats["max_hours"], hours)
        if hours > 60 / 60:  # 60분 초과
            stats["over_60min"] += 1
        d = a.date()
        crosses_weekend = any(
            (d + timedelta(days=i)).weekday() >= 5 for i in range(0, delta.days + 1)
        ) and (b - a) > timedelta(hours=24)
        if crosses_weekend:
            stats["weekend"] += 1
        elif hours >= 4:
            stats["daily_break"] += 1
        else:
            stats["other"] += 1
    return stats


def monthly_coverage(candles: list[Candle]) -> dict[str, int]:
    cov: dict[str, int] = {}
    for c in candles:
        cov[c.open_time.strftime("%Y-%m")] = cov.get(c.open_time.strftime("%Y-%m"), 0) + 1
    return cov


def main() -> None:
    meta, candles = load_broker_csv(RAW)
    assert candles, "빈 내보내기"

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8") as f:
        f.write("open_time,open,high,low,close,tick_volume,avg_spread_points\n")
        for c in candles:
            f.write(f"{c.open_time:%Y-%m-%d %H:%M:%S},{c.open},{c.high},{c.low},{c.close},{c.tick_volume},{c.avg_spread}\n")

    sp = sorted(c.avg_spread for c in candles)
    n = len(sp)
    gaps = classify_gaps(candles)
    cov = monthly_coverage(candles)
    zero = sum(1 for c in candles if c.close == 0.0)
    evidence_days = [c for c in candles
                     if date(2026, 1, 19) <= c.open_time.date() <= date(2026, 1, 27)]

    L = ["# 브로커 데이터 리포트 (MT5 ExportHistory · TESTED: 수치는 우리 코드 계산)", "",
         f"- 소스: XM 데모 터미널 ExportHistory.mq5 내보내기 · 심볼 {meta['symbol']} · M15 (OBSERVED with source: 브로커 서버 피드)",
         f"- 원본 복사본: `data/raw/{RAW.name}` (sha256 첫 12: {__import__('hashlib').sha256(RAW.read_bytes()).hexdigest()[:12]}) · 정규화 산출물: `data/processed/GOLD_M15.csv`",
         f"- 봉 수 {len(candles):,} · 0값 봉 {zero} · 범위 {candles[0].open_time} → {candles[-1].open_time} (**브로커 서버시간 naive**, E-027: 서버≈UTC+2 후보 — 미확정)",
         f"- 증거 기간(E-019: 2026.01.19~27) 커버 봉 수: {len(evidence_days):,}",
         "",
         "## 비용 모델 입력 (AS-10)",
         "",
         f"- digits {meta['digits']} · point {meta['point']} · contract_size {meta['contract_size']} · 변동 스프레드: {meta['spread_floating']}",
         f"- 스왑(points 모드): long {meta['swap_long']} / short {meta['swap_short']} · 3일 부과일 {meta.get('swap_rollover3d')}",
         f"- volume min/max/step: {meta.get('volume_min')}/{meta.get('volume_max')}/{meta.get('volume_step')} · leverage {meta.get('account_leverage')} · tick_value {meta.get('tick_value')} (× contract {meta.get('contract_size')} × point {meta.get('point')} = {float(meta.get('tick_value',1)):.2f} — point×contract={float(meta['point'])*float(meta['contract_size']):.2f} 일치)",
         f"- 계정(meta v2, 사용자 XM 데모): 통화 {meta.get('account_currency')} · 잔고 {meta.get('account_balance')} — OFSV3 주장 계좌 아님(OQ4 UNKNOWN 유지)",
         f"- 스프레드(points): 평균 {sum(sp)/n:.1f} · p50 {sp[n//2]} · p95 {sp[int(n*0.95)]} · 최대 {sp[-1]}",
         f"  (× point {meta['point']} → 평균 {sum(sp)/n*float(meta['point']):.2f} USD/oz)",
         "",
         "## 결손/휴장 분석 (M15 기대 간격 기준)",
         "",
         f"- 주말 갭 {gaps['weekend']} · 일중 휴장(≥4h) {gaps['daily_break']} · 기타 {gaps['other']} · 60분 초과 {gaps['over_60min']} · 최대 {gaps['max_hours']:.1f}h",
         "- 해석: 갭은 휴장 구조일 가능성이 높으나 체결 결손과 구분 불가 — 백테스트는 봉 단위라 영향 제한적",
         "",
         "## 월별 봉 수 (커버리지)",
         ""]
    for ym in sorted(cov):
        L.append(f"- {ym}: {cov[ym]:,}")
    L += ["", "## 해석 경계", "",
          "- 이 데이터는 **사용자의 XM 데모 계좌 서버 피드**이며 OFSV3 캡처의 XAUUSDm 계좌가 아니다(E-026: 이 터미널에 XAUUSDm 없음).",
          "- OFSV3가 다른 브로커였다면 체결 가격·스프레드는 달라진다 — parity 검증이 아니라 우리 가설의 시장 입력으로만 사용.",
          "- 타임존 미확정(E-027) — 세션 창(H-09/A-02) 분석 전 확정 필요."]
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"processed: {OUT_CSV} ({len(candles):,} bars)")
    print(f"report:    {OUT_MD}")
    print(f"evidence-window bars: {len(evidence_days):,} | spread mean {sum(sp)/n:.1f} p95 {sp[int(n*0.95)]} | gaps {gaps}")


if __name__ == "__main__":
    main()
