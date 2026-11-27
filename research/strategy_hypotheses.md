# 전략 가설 명세서 — H-01~H-10 (plan §5, Phase 3)

**이 문서는 OFSV3의 실제 공식이 아니라, 공개 설명에서 관찰된 기능 단서를 반증 가능한
형태로 독립 모델링한 후보 가설이다.** 각 가설의 상태는 INFERRED(단서로부터의 추정)다.
근거로 인용하는 E-xxx는 2026-11-27 사본 9장 판독으로 갱신되었다 (`evidence/ledger.md`)
— 단 전부 ChatGPT 재저장 **사본 기준** (`verified_against_original=false`)이며,
plan 초안 대비 변경점: E-010은 Pine이 아니라 MQL5 코드로 정정, E-012(Pine 연동)는
사본 기준 UNSUPPORTED로 강등.

파라미터 기본값은 **사전(a priori) 연구 선택**이며 미래 데이터를 참조하지 않았고,
OFSV3의 실제 설정이 아니다 (plan §9 Phase 3 완료 기준). 분포 기반 값(예: 변동성
 분위수)은 훈련 구간에서만 계산한다.

구현 위치 (설계 D1 배치): 신호·필터 → `src/signals/`, 랏·한도 → `src/risk/`,
주문 관리 → `src/execution/`, 실험 배선 → `src/backtest/`.

---

## H-01 — N-bar Breakout (단서: E-002 M15, E-009 Breakout Long/Short 라벨)

- **규칙**: 확정 봉 기준, 종가가 직전 N봉 고가 최대값 초과 시 long, 직전 N봉 저가
  최소값 미달 시 short. 진입은 다음 봉 open (인트라바 신호 금지, plan §4.3).
- **파라미터**: `breakout_lookback_bars = 20` (M15 기준 5시간). 변형 그리드 10/20/40.
- **손절**: 돌파 봉 저가(단순 변형) — H-06 랏 계산의 입력이므로 손절 없는 변형은 주문 거부.
- **반증 조건** (plan §5): 비용 반영 후 기대값 ≤ 0, OOS 성과 소멸 → 기각.
- **테스트**: baseline 4(N-bar breakout)와 동일. `tests/` — 알려진 3봉 시나리오에서
  신호 발생 bar_time 검증.
- **Phase 8 판정 (2026-11-27)**: 반증 조건(기대값 ≤ 0)은 **충족되지 않음** — walk-forward
  OOS 기대값 양(+)·비용2배 생존. 그러나 게이트 ②(집중도) 실패로 **단독 전략으로 부적격**:
  순익이 소수 장기 추세 거래에 집중(top5 > 100%). 관찰(가설 아님): 고정 ATR 스탑 + 익절
  구조 없음이 집중의 원인 후보 — 다음 탐색은 청산 구조(트레일링/부분 익절)와의 조합.

## H-02 — AutoTrend 방향 필터 (단서: E-007 AutoTrend)

- **규칙**: H-01 신호를 SMA(trend_sma_period) 위치·기울기와 일치하는 방향만 허용.
- **파라미터**: `trend_sma_period = 200` (M15 ≈ 50시간). 상위 시간봉 변형(M15→H1 집계)은 2차 실험.
- **반증 조건**: 추세 필터가 H-01 대비 OOS 성과를 개선하지 못함 → 필터 기각.
- **구현**: `src/signals/` 내 방향 필터 스테이지 (ablation: on/off).
- **Phase 8 판정 (2026-11-27, `research/phase8_walkforward.md`)**: 역가설 **H-02rev
  (필터 제거가 낫다) 기각** — 사전등록 게이트 ② 실패(PF 1.24 통과·n 396 통과이나
  top5 기여 104% > 60%: 순익이 2026-05 단일 레짐에 집중). ①(기대 3.01)·③(비용2배
  붕괴 없음)은 통과. 대조군 A(필터 포함)도 top5 126%로 ② 실패 → **H-01±H-02 조합은 이
  피드에서 게이트 미달**. ablation의 +845 관찰은 게이트 기준 하에서 폐기(사전등록 §6).
  H-02 자체(필터 개선)도 이 데이터로 지지되지 않음 — 두 구성 모두 집중도 실패.

## H-03 — Volume Search (단서: E-013)

- **규칙**: 신호 봉의 tick volume가 SMA(volume_ma_period) 이상일 때만 진입 허용.
- **파라미터**: `volume_ma_period = 20`, `volume_threshold_ratio = 1.0`.
- **주의** (plan §6.2): XAUUSD CFD의 브로커 tick volume는 글로벌 거래량이 아니다.
  데이터 공급자에 tick volume 제공 여부가 없으면 이 가설은 **검증 불가로 기록**하고
  추정으로 채우지 않는다.
- **반증 조건**: OOS 성과·낙폭·비용 개선 없음 → 기각.

## H-04 — Volatility Filter (단서: E-013)

- **규칙**: ATR(atr_period)/close가 훈련 구간 p(`volatility_block_quantile`) 초과 시
  신규 진입 차단 (기존 포지션 청산 아님).
- **파라미터**: `atr_period = 14`, `volatility_block_quantile = 0.95` (훈련 구간 전용 계산).
- **반증 조건**: 급변동 제한이 손실만 줄이고 기대수익을 과도하게 훼손하거나 OOS 불안정 → 기각.

## H-05 — 指標避け 뉴스 회피 (단서: E-007)

- **규칙**: 고위험 경제지표 발표 전후 `news_block_minutes` 동안 신규 진입 금지.
- **파라미터**: `news_block_minutes = 15` (plan §8.1 실험 출발값).
- **하드 의존**: 캘린더 데이터 소스·타임존 미확정 (A-02). 소스 확보 전에는 합성
  이벤트 창으로 메커니즘 테스트만 하고 실제 성과 검증은 보류.
- **반증 조건**: 비용 포함 결과에서 개선 없음 → 기각.

## H-06 — AutoLot 위험예산 랏 (단서: E-005 `AutoLot 0.01~10` CLAIMED)

- **규칙**: plan §8.2 산식 그대로 — `risk_cash = equity × risk_fraction`,
  `loss_per_lot = |entry−stop| 환산 + commission/lot + slippage/lot`,
  `lot = clamp(floor_to_volume_step(risk_cash/loss_per_lot), min_lot, max_lot)`.
- **파라미터**: `risk_per_trade_pct = 0.25` (config/research.yaml). `0.01~10`은
  게시물 표시 범위일 뿐 우리 기본 범위가 아니다 (plan §8.2).
- **강제**: 손절 미정의 전략은 주문 거부 (`reject_if_stop_missing: true`).
- **반증 조건**: 의도 위험한도 초과 또는 브로커 사양 왜곡 → 구현 결함으로 수정 후 재검증.
- **테스트** (plan §12.1): lot rounding min/max/step, stop 거리→현금 위험 변환.

## H-07 — Hedge Style / 両建て (단서: E-006 — 라벨 OBSERVED, 의미 CLAIMED; 코드 `isHedge` 식별자 OBSERVED E-022)

- **규칙**: 4 모드 별도 실험 — `NETTING` / `HEDGING` / `PARTIAL_HEDGE` / `NO_HEDGE`
  (plan §8.3). 각 모드는 gross/net exposure, margin, spread, swap, 청산 시나리오를 보고.
- **파라미터**: `hedge_mode = "NETTING"` 기본. 헤지는 노출 구조 변경이며 손실 제거가 아니다.
- **반증 조건**: 헤지가 비용만 늘리거나 손실을 고착하고 OOS 효용 없음 → 모드 기각.

## H-08 — 주문 분산 (단서: E-014)

- **규칙**: 목표 랏을 `order_split_children`개의 자식 주문으로 분할 체결.
- **파라미터**: 기본 1(비분할), 실험값 3.
- **반증 조건**: 체결비용·슬리피지가 감소하지 않거나 악화 → 기각.
- **주의**: 틱/호가 깊이 데이터 없으면 슬리피지 모델 가정의 산물임을 리포트에 명시.

## H-09 — 세션 운용 (단서: E-021 — 두 CLAIMED 값 상충, A-02)

- **규칙**: `session_start`/`session_end` 창 밖에서 신규 진입 금지.
- **현재 상태**: 슬라이드 `9:00~23:00`(F-006)과 본문 `09:00~25:00`(F-009)가 상충하고
  타임존도 미확인 → 창 값 **null = 검증 보류** 유지. 창 변형(23시/25시 종료)은
  확정 전 그리드 실험 후보로만 둔다. 브로커 서버 시간 분해 실험(서버 00:00 기준 vs
  UTC 기준)으로 시간대 효과 존재 여부만 먼저 확인.
- **반증 조건**: 시간대 효과가 데이터 구간 변경 시 사라짐 → 기각.

## H-10 — 수익금 재투자 (단서: E-014)

- **규칙**: `compounding: true` — 일 단위 위험 예산을 현재 Equity로 재계산 (단순 복리).
- **반증 조건**: DD 또는 손실 꼬리 악화 → 비복리(고정 랏) 대비 열화로 기록.

---

## 베이스라인과 ablation (plan §5.1)

1. No-trade — 파이프라인·성과 계산 검증
2. Buy-and-hold — 비용·데이터 기준 비교용 (XAUUSD 적합성 주의)
3. 단순 MA 추세 (H-02 단독)
4. 단순 N-bar breakout (H-01 단독)
5. H-01 → +H-02 → +H-03 → +H-04 → +H-05 순 ablation 사다리 (복합 전략 동시 최적화 금지)

각 단계는 동일 데이터·동일 비용 조건(config/research.yaml)에서 실행하며, 결과는
`reports/ablation_results.md`에 상태 태그와 함께 기록한다.
