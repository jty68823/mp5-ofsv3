# Phase 8 사전등록 (preregistration) — walk-forward OOS + 비용 스트레스

**이 문서는 walk-forward 숫자를 보기 전에 작성·커밋된다.** 이후 게이트 기준을 바꾸면 무효.

상태: 설계 Success Criteria ①~⑤의 첫 정식 판정 시도. ④(paper 백테스트-실시간 차이)는
Phase 9에서, ⑤(live 주문 비활성 확인)는 구조 테스트로 별도 판정.

## 1. 편향 공개 (fromnow)

- 주 변형(B)은 2026-11-27 전 구간 ablation에서 선택됐다(`research/backtest_ablation.md`).
  따라서 이 walk-forward는 **맹검 테스트가 아니라 사전등록 확인 테스트**다. 통과해도
  "생존 후보"일 뿐이며, 진짜 forward OOS는 Phase 9 paper(신규 데이터)다.
- 파라미터는 전부 AS-09 사전값 — walk-forward 구간별로 재조정하지 않는다.

## 2. 가설·변형

| id | 변형 | 내용 |
|---|---|---|
| A (대조) | baseline | bo20 + trend(SMA200) + volume + 변동성 차단 (Phase 5와 동일) |
| B (주 가설) | H-02rev | bo20 + volume + 변동성 차단, **trend 필터 없음** — "GOLD M15에서 SMA200 추세 확인은 해롭다" |

그 외 변형 없음 (ablation에서 이미 손실 확인 — 8단계 재검증 대상 아님).

## 3. 분할 (walk-forward)

- 테스트 구간: **2026-02 ~ 2026-11 월별 10개 세그먼트** (서버시간 naive, E-027).
- 각 세그먼트: 세그먼트 시작 전 **500봉 warm-up**(≈5거래일) 후 시작. H-04 문턱은
  세그먼트 직전 384봉 ATR 분포로만 계산 — 미래 참조 없음(엔진 look-ahead 정책 유지).
- 세그먼트마다 백테스트 독립(초기 10,000 USD). 진입시각이 세그먼트 내인 trade만 OOS 표본.
- 사이징/한도: Phase 5와 동일 — 0.25%/거래(복리), 일중 −1%, MDD −5% halt, 동시 3,
  leverage 1000 마진체크, 스왑 수요일×3 (meta v2, E-028).

## 4. 비용

- 기본: 실측 스프레드(봉 avg) + 스왑(POINTS), 커미션/슬리피지 0 (UNKNOWN — assumptions §4).
- 스트레스: `cost_multiplier=2.0` (spread/swap/comm/slip 동시 2배) — 게이트 ③.

## 5. 게이트 기준 (사전등록 수치)

풀(pooled)은 10개 세그먼트의 OOS trade 합산, 세그먼트 지표는 참고 보고.

- **① 기대값**: pooled OOS `expectancy_net > 0` (비용 차감 후).
- **② PF·집중**: pooled `PF ≥ 1.2` AND pooled `n_trades ≥ 30` AND
  `top5_net_share ≤ 0.60` (극소수 거래 집중 배제 — 문턱 60%는 사전 임의설정).
- **③ 비용2배 스트레스**: (a) 어떤 세그먼트도 `final_balance ≤ 0` 아님,
  (b) `마진부족` 이벤트 없음, (c) `max_open_lots`가 세그먼트당 사이징 상한×3 이내
  (구조적 노출 상한), (d) MDD halt 발동 시 이후 신규 진입 없음(엔진 테스트로 보증).
- 보조(게이트 아님): 양(+)의 세그먼트 수 / 10, 세그먼트별 MDD 분포.

## 6. 판정 결과 처리

- 게이트 ①②③의 판정 대상은 **B(주 가설)** 다. A는 대조군 — A의 통과/실패는 B 판정에 영향 없음.
- B 통과(①②③ 모두) → Phase 9 paper 연결 후보(사용자 승인 필요).
- B 실패 → H-02rev **기각**을 hypothesis register에 기록하고 ablation 관찰을 폐기.
- 부분 통과(예: ①만) → 게이트 미달. 부분 점수로 기준을 완화하지 않는다.
