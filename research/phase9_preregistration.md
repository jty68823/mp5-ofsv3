# Phase 9 사전등록 — Paper Trading 실시간 검증 (게이트 ④)

> **작성 시점**: 실시간 데이터 수신 전 (paper trading 시작 전 커밋 예정).  
> **게이트 기준**: 설계 Success Criteria ④ — paper 단계 백테스트-실시간 차이 설명 가능.  
> **사전 고정**: Phase 8g G2 파라미터 그대로 사용, 게이트 완화 금지.

---

## 1. 배경 및 목표

| Phase | 결과 | 의의 |
|-------|------|------|
| 8g G2 | **①②③ 모두 통과** — expectancy 2.16, PF 1.25, top5 37%, cost2 net 1183.67 | **최초 게이트 완전 통과** 메커니즘 확정 |

**목표**: Phase 8g G2(복합 레짐 미세조정)를 **실시간 paper trading**으로 검증하여 게이트 ④ 통과.

**게이트 ④ 정의**: paper 백테스트(OOS walk-forward)와 실시간 paper trading 간 **성과 차이를 정량적으로 설명 가능**해야 함. 차이 발생 시 원인(슬리피지, 체결 지연, 스왑 차이, 데이터 차이 등) 특정 및 허용 범위 내 여부 판단.

---

## 2. 검증 대상 전략 (Phase 8g G2 동일 파라미터 고정)

```python
SignalConfig(
    use_trend=False, use_volume=False, use_vol_block=False,
    entry_mode="breakout", use_composite_regime=True,
    adx_period=14, adx_threshold=25.0,
    # 추세 레짐 (Phase 8g 값)
    trend_atr_stop_mult=3.0,
    trend_trailing_atr_mult=1.8,
    trend_tp_r_multiples=((1.8, 0.4),),
    trend_max_hold_bars=150,
    # 횡보 레짐 (Phase 8g 값)
    range_atr_stop_mult=1.2,
    range_trailing_atr_mult=None,
    range_tp_r_multiples=((1.0, 1.0),),
    range_max_hold_bars=36,
    # BB+RSI (Phase 8g 값)
    bb_period=20, bb_mult=2.0,
    rsi_period=14, rsi_oversold=25.0, rsi_overbought=75.0,
    # Phase 8g 신규 필터
    range_bb_width_min_pct=0.005,
    range_adx_max=20.0,
)
```

---

## 3. Paper Trading 환경

| 요소 | 설정 |
|------|------|
| **플랫폼** | MT5 + XM 데모 (JPY Standard, XMTrading-MT5 3) |
| **심볼** | GOLD (XM에서 XAUUSDm 없음, E-026 확인) |
| **타임프레임** | M15 |
| **레버리지** | 1000 |
| **초기 자본** | 10,000 USD (walk-forward 세그당 독립 자본과 동일) |
| **랏 사이징** | 고정분율 0.25% 복리 (SizingConfig 동일) |
| **위험 한도** | 일손실 1%, MDD 5%, 최대 3포지션 (LimitConfig 동일) |
| **비용 모델** | 실시간 스프레드/슬리피지/스왑/수수료 (CostModel 동일, cost_multiplier=1.0) |
| **실행 모드** | `DRY_RUN=true` — 실주문 비활성화, 시뮬레이션만 |

---

## 4. Paper Trading 기간 및 데이터 수집

| 항목 | 값 |
|------|----|
| **최소 기간** | 4주 (28거래일) — 통계적 유의성 확보 |
| **목표 거래수** | ≥ 30건 (게이트 ② n≥30 조건과 일치) |
| **데이터 수집** | 실시간 틱/1분봉 → M15 봉 구성, 체결가/슬리피지/스왑 기록 |
| **비교 기준** | 동일 기간 백테스트(확정봉 기준) vs paper trading(실시간 체결) |

---

## 5. 비교 지표 및 허용 범위 (사전 고정)

| 지표 | 백테스트 기대값 (Phase 8g G2 풀) | Paper 허용 범위 | 판정 |
|------|--------------------------------|----------------|------|
| **기대값/거래** | 2.16 USD | ≥ 1.50 USD (≥ 70%) | 설명 가능하면 통과 |
| **Profit Factor** | 1.25 | ≥ 1.15 | 설명 가능하면 통과 |
| **Top5 집중도** | 37% | ≤ 60% (게이트 동일) | 통과 필수 |
| **거래 수 (4주)** | ~170 (월 681/10 ≈ 68) | ≥ 30 | 통과 필수 |
| **MDD** | ~3.5% (월평균) | ≤ 10% (탐색 우선순위) | 초과 시 열화 신호 |
| **비용2배 스트레스** | PF 1.20 | N/A (paper는 1배) | 별도 검증 안 함 |

**차이 설명 필수 항목**:
1. 평균 슬리피지 (진입/청산 각각) — 백테스트 가정(adverse slippage) 대비
2. 체결 지연 (신호 발생 → 실제 체결까지 바 수)
3. 스왑 차이 (서버 시간 기준 rollover 실제 적용 vs 백테스트 가정)
4. 스프레드 분포 차이 (실시간 vs 과거 평균 41.1p)
5. 누락/거절 주문 여부 (마진부족, 한도 차단 등)

---

## 6. 구현 계획

| 단계 | 작업 | 산출물 |
|------|------|--------|
| 9-1 | MQL5 Paper Engine (Engine.mqh + Logger.mqh) — DRY_RUN 모드 | `mql5/Include/Engine.mqh`, `mql5/Include/Logger.mqh` |
| 9-2 | Python 종합 리포터 — 실시간 메트릭 수집/비교 | `scripts/paper_trading_reporter.py` |
| 9-3 | MT5 터미널에 EA 배포, 4주 실행 | 실시간 로그/DB |
| 9-4 | 기간 종료 후 비교 분석 리포트 | `research/phase9_paper_trading.md` |

---

## 7. 게이트 ④ 판정 규칙 (불변)

| 조건 | 통과 기준 |
|------|-----------|
| **필수** | 실시간 paper 거래수 ≥ 30 |
| **필수** | 실시간 paper top5 ≤ 60% |
| **필수** | 백테스트 vs paper **차이 원인 정량 설명** (슬리피지/체결지연/스왑/스프레드/누락주문) |
| **조건부** | 기대값/거래 ≥ 1.50, PF ≥ 1.15 — 미달 시 차이 설명 후 허용 여부 판단 |
| **불가** | 설명 불가능한 편차 (예: 백테스트 +1000 vs paper -500, 원인 불명) |

**종합**: 필수 3개 + 조건부 설명 완료 → **PASS (Phase 10 live 검토 가능)**

---

## 8. 산출물 경로

| 파일 | 용도 |
|------|------|
| `research/phase9_preregistration.md` | 이 문서 (사전등록) |
| `mql5/Include/Engine.mqh` | Paper EA 핵심 로직 |
| `mql5/Include/Logger.mqh` | 구조화 로깅 |
| `scripts/paper_trading_reporter.py` | 실시간/백테스트 비교 리포트 생성 |
| `research/phase9_paper_trading.md` | 최종 판정 리포트 |

---

## 9. 사전등록 커밋 해시 (실행 후 기록)

- 사전등록 커밋: _______________ (paper 시작 전)
- 결과 커밋: _______________ (4주 종료 후 리포트 생성)

---

**작성자**: 연구자 (Claude Code 협업)  
**일시**: 2026-11-28 (Paper trading 시작 전 작성 완료)