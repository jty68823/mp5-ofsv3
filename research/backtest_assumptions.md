# 백테스트 엔진 가정·한계 (Phase 5)

상태 태그: 엔진 동작 자체는 **TESTED** (`tests/unit/test_engine.py` 등 30 테스트).
시장 입력 가정은 아래 태그대로 — 모르는 것은 UNKNOWN으로 남긴다.

## 1. look-ahead bias 정책 (TESTED로 강제)

- 전략 함수는 `candles[:i+1]` — **확정(close된) 봉까지**만 받는다. 테스트
  `test_no_lookahead_strategy_sees_only_confirmed_bars`가 호출 i에서 정확히 i+1개만
  노출되는 것을 검증한다.
- close 기준 신호 → 체결은 **다음 봉 open**. 같은 봉 내 close→체결 경로 없음.
- 진입 사이징에 쓰는 equity도 **체결 봉의 open 시점** 평가값(그 봉 close를 미리 안 씀).
- 미해결 잔여: 봉 평균 스프레드(`avg_spread_points`)를 open 체결에 사용 — open 순간의
  실제 스프레드는 봉 평균과 다를 수 있다(근사, 방향성 없음). tick 데이터가 있으면 개선 가능.

## 2. 봉 내(same-bar) 체결 순서와 OHLC 경로 불확실성

M15 봉은 open/high/low/close만 주므로 봉 내 도달 순서를 알 수 없다. 정책(보수 방향):

1. 대기 주문을 **open**으로 체결.
2. 스탑을 bar H/L로 체크 — **진입과 스탑 히트가 같은 봉이면 체결 후 스탑** 순서.
   스탑과 (반대 신호 청산·TP 등) 경쟁 이벤트가 같은 봉이면 **스탑 우선**.
3. 갭으로 스탑을 넘으면 stop 가격이 아니라 **open**으로 체결(슬리피지 방향 유지).
4. close로 equity 마킹 → 전략 호출.

- TP/미결익 실현을 봉 내 고가에 체결하는 식의 낙관 경로 없음(스탑·signal 청산만 존재).
- 이 정책의 편향 방향: 스탑 우선은 보수적(손실 조기 확정). 반대로 실제 시장에서는
  high 먼저 도달해 TP가 먼저 터질 수 있음 → 백테스트는 보수 쪽으로 치우침(문서화).

## 3. 가격 기준 (OBSERVED)

- MT5 `CopyRates` OHLC는 **bid** 가격 → `price_basis="bid"`, ask = bid + spread(봉 avg).
  매수 체결 ask / 매도 체결 bid. Dukascopy mid 경로와 혼용 금지(`price_basis="mid"` 분기).
- 손익은 체결가(fill) 기준 — 스프레드는 체결가에 내재(별도 이중계상 없음).
  `spread_cost()`는 보고용 참고치.

## 4. 비용 모델 입력

| 항목 | 값 | 상태 |
|---|---|---|
| point / contract_size | 0.01 / 100 | OBSERVED (ExportHistory meta) |
| 스왑(POINTS) | long −69.5 / short +15.07 points/lot/day | OBSERVED |
| 스왑 3일 부과일(rollover3days) | WEDNESDAY → `swap_triple_weekday=2` 적용 | OBSERVED (meta v2, E-028) |
| 커미션 | 0.0 (XM Standard로 알려졌으나 실측 미확보) | UNKNOWN — config knob |
| slippage | 0.0 기본, 결정론적 adverse points | UNKNOWN(분포 추정 아님) — 스트레스용 |
| 스프레드 | 봉별 avg_spread_points 실측 (평균 41.1p, p95 52p) | OBSERVED |
| leverage / margin | 1000 → 마진부족 진입거부 활성 | OBSERVED (meta v2, E-028) |
| volume step/min/max | 0.01 / 0.01 / 50.0 | OBSERVED (meta v2, E-028) |

- 게이트 ③(비용 2배)은 `cost_multiplier=2.0` 하나로 spread/slippage/commission/swap 동시 2배.

## 5. 통화 경계

- GOLD 손익 단위는 **호출 통화(USD)**. 사용자 XM 데모 계좌 통화는 JPY —
  USD→JPY 환전 효과는 Phase 5 범위 밖(백분율 지표만 비교 가능). 설계 OQ4(주장 계좌 통화)는
  여전히 UNKNOWN.

## 6. 스왑·일 경계

- 서버일 변경(봉 open_time의 날짜 변화) 시점에 오픈 포지션へ 스왑 부과.
  타임존 미확정(E-027: 서버≈UTC+2 후보)이 스왑 부과 시점 수 시간 오차를 의미 —
  스왑은 일 합산이라 총액에는 영향 없음.
- 수요일 3일 부과: meta v2가 `SYMBOL_SWAP_ROLLOVER3DAYS=WEDNESDAY` 수출(E-028) →
  `swap_triple_weekday=2`(Mon=0)로 적용. 부과 시점의 수 시간 오차는 타임존 미확정(E-027) 잔여.

## 7. martingale/노출 통제 (구조적)

- 사이징은 거래당 위험 고정비율 — equity 감소 → 랏 감소. 손실 후 증액이 구조적으로 불가
  (`test_martingale_is_structurally_impossible`).
- 전략이 `Intent.lots`를 지정해도 **리스크 사이징 상한 이내로만** 허용(상한 초과 시 축소).
- 한도 위반(일중 손실/MDD/max positions/gross lots/마진)은 조용한 생략이 아니라
  `events`에 사유가 기록된다 — 감사 가능.

## 8. MDD halt의 의미 (TESTED semantics)

- `max_equity_drawdown_pct` 위반 시 **신규 진입만 차단**하고 열린 포지션은 청산하지 않는다
  (sticky halt). 따라서 halt 이후에도 마크 equity는 움직이고, 보고되는 equity MDD는
  halt 전 포지션의 미실현 반납분을 포함한다 — ablation의 20%대 MDD는 이 구조의 산물이지
  회계 오류가 아니다(Σtrade.net = final−initial 일치 확인).
- MDD ≤10%는 탐색 우선순위(열화 신호)이지 실패 판정이 아니고, halt 발동 자체는
  게이트 ③('계좌 붕괴 없음')의 긍정 증거로 읽는다 — 붕괴 여부는 비용2배 스트레스와
  노출 상한으로 판단한다.
