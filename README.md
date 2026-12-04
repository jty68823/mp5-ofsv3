# OFSV3 관찰 기반 역설계 연구

Instagram `@huga_rux`가 소개한 XAUUSD 자동매매 시스템 `OFSV3`를, 공개 캡처에서 관찰 가능한
단서만으로 독립적으로 재구현·검증하는 **개인 연구 프로젝트**.

> **이 저장소의 모든 산출물은 "OFSV3 원본 복제"가 아니라 "공개 관찰 기반 독립 연구 구현"이다.**
> (plan.md §1.2 DoD 11)

- 설계 문서(APPROVED): `~/.gstack/projects/USER/USER-no-repo-design-20261125-000152.md`
- 작업 계획서: `plan.md` (v1.0, 2026-11-24, 루트에 사본 보관)

## 안전 경계 (모든 단계에서 강제)

- 실주문 **항상 OFF**: `runtime.live_trading_enabled: false`, MQL5 `DRY_RUN=true` 기본값.
  명시적 사용자 승인 없이는 어떤 경로에서도 활성화 불가.
- Martingale / 무제한 grid / 손실 만회형 랏 증액 금지 (`config/research.yaml`에서 false 고정).
- 증거 원본 이미지는 read-only, 원본 데이터 무수정, 실행 로그·설정 hash 보존.

## 상태 태그

모든 주장·수치·리포트에는 다음 중 하나의 상태가 붙는다 (plan.md §0.1):

| 태그 | 의미 |
|---|---|
| OBSERVED | 캡처에서 직접 관찰된 사실 |
| CLAIMED | 게시물/화면의 주장 (검증 안 됨) |
| INFERRED | 관찰로부터의 추정 |
| UNKNOWN | 알지 못함 — 모르는 채로 둔다 |
| TESTED | 이 저장소의 코드/테스트로 검증됨 |

## 현재 상태 (2026-11-27, 증거 사본 9장 판독 후)

| 항목 | 상태 |
|---|---|
| Phase 0 Evidence Ledger | **완료(사본 기준)** — F-001~F-009 해시 등록, E-001~E-024 장부 기입. 전부 `verified_against_original=false` (ChatGPT 재저장 사본) |
| Phase 1 플랫폼 판별 | **완료** — MT5/MQL5 (OBSERVED, 사본 기준). 코드 프레임은 MQL5 API(E-010 정정), Pine 증거 없음 → E-012 UNSUPPORTED |
| Phase 2 회계 감사 | 완료 — `src/analytics/performance.py` (19 테스트) + `research/performance_claim_audit.md`. 신규 모순 E-018/E-021로 결론 강화 |
| Phase 3 가설 명세서 | 완료 — H-01~H-10 + assumption_register(AS-12 신규) + config `hypotheses:` |
| Phase 4 데이터 | **완료** — XM 데모 ExportHistory(GOLD M15) 21,478봉 (2026-01-02~11-27 서버시간, meta v2 재수출 E-028) ingest: `data/processed/GOLD_M15.csv` + `research/broker_data_report.md`. Dukascopy는 429/경로 미검증으로 보류 |
| Phase 5 백테스트 엔진 + ablation | **완료** — `src/backtest/engine.py` + `execution`/`risk`/`analytics/metrics`/`signals` (68 테스트). 확정봉 신호→다음봉 open 체결(look-ahead 테스트로 강제), 스탑 우선·갭 open 체결, 스왑(수요일×3)/수수료/마진(leverage 1000) known-scenario 검증, 비용0 vs 비용포함 나란히 검증. 가정·한계: `research/backtest_assumptions.md`. 실데이터 ablation 수행(`research/backtest_ablation.md`): 사전값 baseline PF 0.64(손실), trend 필터 제거가 유일한 흑자 변형(PF 1.66, 비용2배에도 +671) — in-sample 메커니즘 관찰일 뿐 게이트 판정 아님(OOS/walk-forward = Phase 8) |
| Phase 6 Pine | **근거 소멸 — 우선순위 강등** — 사본에 Pine 증거 없음. TradingView 플랜 확인 전까지 게이트 잠금 유지 |
| Phase 7 MQL5 | **게이트 해제** — MT5 터미널 + XM 데모계정(JPY Standard, 서버 XMTrading-MT5 3) 확인 (2026-11-27). 자격증명은 저장소에 보관하지 않음 |
| Phase 8 OOS/게이트 | **1차 판정 완료** — 사전등록(cf89dc2, 숫자 열람 전) → walk-forward 10세그먼트(`research/phase8_walkforward.md`): B(H-02rev) ①PASS(기대 3.01)·③PASS(비용2배 생존)·**②FAIL(top5 104% 집중) → 기각**(register 기록). 대조군 A도 ②FAIL(126%) — H-01±H-02는 집중도 게이트 미달. ⑤ 구조 테스트: `tests/unit/test_safety_gates.py` 통과. ④=Phase 9 유보 |
| Phase 8b 청산 구조 | **완료** — 사전등록(cea5ff0) → 3종(B1 트레일링/B2 부분익절/B3 결합) 전면 기각(`research/phase8b_walkforward.md`). B1: ①PASS·③PASS·②FAIL(top5 170%). B2/B3: ①FAIL·②FAIL. 고정스탑+청산구조만으로는 게이트 미달. |
| Phase 8c 레짐/세션 | **완료** — 사전등록(작성 후) → 3종(C1 세션/C2 변동성레짐/C3 결합) 전면 기각(`research/phase8c_walkforward.md`). C1: ①PASS·③PASS·②FAIL(top5 302%). C2: ①PASS·③PASS·②FAIL(top5 71%). C3: ①FAIL·②FAIL. 필터만으로는 2026-05 단일레짐 집중 해소 불가. |
| Phase 8d 풀백 진입 | **완료** — 사전등록 → 3종(D1 풀백/D2 풀백+세션/D3 풀백+레짐) 전면 기각(`research/phase8d_walkforward.md`). D1: ①PASS·③PASS·②FAIL(top5 286%). D2: ①FAIL·②FAIL. D3: ①PASS·③PASS·②FAIL(top5 187%). 풀백으로도 2026-05 단일레짐 집중 해소 불가. |
| Phase 8e 동적 스탑 | **완료** — 사전등록 → 2종(E0 대조 고정2.0×/E1 ADX 레짐별) 전면 기각(`research/phase8e_walkforward.md`). E0: ①PASS·③PASS·②FAIL(top5 125%). E1: ①PASS·③PASS·②FAIL(top5 790%, 기대값 77% 감소, 비용2배 음전). ADX 레짐 분류가 M15에서 역효과. |
| Phase 8f 복합 레짐 | **완료** — 사전등록 → 2종(F0 대조/F1 전용 로직) 게이트 판정(`research/phase8f_walkforward.md`). F0: ①PASS·③PASS·②FAIL(top5 125%). **F1: ①PASS·②부분통과(top5 27% ✅ PF 1.18✗)·③PASS(cost2 net 865.90)**. **최초로 top5 집중도 게이트 통과**(125%→27%), 단 PF 1.2 미달. 복합 레짐 접근법 메커니즘 검증. |
| Phase 8g 미세조정 | **완료** — 사전등록(`research/phase8g_preregistration.md`) → 3종(G0/G1/G2) 게이트 판정(`research/phase8g_walkforward.md`). G0: ①PASS·③PASS·②FAIL. G1(8f 원본): ①PASS·③PASS·②FAIL(PF 1.18). **G2(8g 개선안): ①PASS·②PASS(PF 1.25, top5 37%)·③PASS(cost2 net 1183.67) — 전체 게이트 최초 통과!** 횡보 레짐 필터 강화(RSI 25/75, BB폭 0.5%, ADX≤20) + 추세 레짐 청산 최적화(트레일링 1.8, 부분익절 R=1.8×40%)로 PF 1.18→1.25 달성. Phase 9 paper 후보. |
| Aurum-Lux 조사 | **완료** — `aurum-lux.net`(@huga_rux) 크롤링 → `research/aurum_lux_intelligence.md` 작성. 핵심 발견: OFS v2는 **M5 타임프레임**, **Auction Theory/Volume×Price Action**, **Doo Prime 0.1 pips**, **BB(20,2.0) 렌지 필터**, **스프레드 적응형 진입**, **Auto-SL**, **JST 08:00~03:00 운용**, **뉴스 30분 회피**, **센트 계좌 최적화**. 우리 Phase 8g G2(M15, 복합 레짐, PF 1.25)와 패러다임·환경 상이. BB 20/2.0 파라미터 일치 확인. `config/research.yaml`에 `aurum_lux_reference` 섹션 추가, `strategy_hypotheses.md`에 H-14 기록. |
| Instagram Reels 분석 | **완료** — @huga_rux 릴스 12개 전수 분석 → `research/instagram_reels_intelligence.md` 작성. 핵심 발견: **4대 필터 아키텍처**(Max Loscap, SessionFilter, Volume Searcher, Volatility Filter), **다중 기간 볼륨 분석**(1월/2주/1주/2일/1일/4시간), **VWAP 컨플루언스**, **세션별 파라미터**(아시아/런던/뉴욕), **VAH/VAL 타겟팅**, **피보나치형 랏 멀티플라이어**(1,2,3,5,8), **70% 증거금 캡**, **필터 불일치=보수적 진입 차단**, **사전 주문 판단 파이프라인** 개선. BB(20,2.0) 파라미터 일치 재확인. `strategy_hypotheses.md`에 H-15 기록. |
| Reels 화살표/주문 분석 | **프레임 추출 완료(54장)** — 12개 릴스 비디오에서 차트 프레임 54장 추출(`~/.gstack/browse-reports/2026-11-29-reels-detailed/`). "화살표=주문" 원칙하에 상세 분석 프레임워크 작성(`research/reels_detailed_order_analysis.md`). 화살표 분류체계(▼숏/▲롱/◆부분익절/■청산/●난핀/★VAH/VAL/✕필터차단) 정의. 다음: 각 프레임 육안 검수로 주문 DB 구축. |
| Phase 9 Paper Trading | **가상 체결 엔진 수정, MT5 검증 대기** — 기본 EA는 릴 돌파 재현 프로필이며, 완화된 Phase 8h와 테스터 전용 그리드 재생을 선택할 수 있다. 사전등록한 G2와 규칙이 다르므로 게이트 ④는 미확정이다. 아래 MT5 실행 절차 참조. |
| MT5 환경 | 설치됨 (terminal64/MetaEditor64/metatester64) + 데모 로그인 완료. E-026: XM 데모에 `XAUUSDm` 없음(금=GOLD) → 'XAUUSDm=XM 접미사' 후보 기각 — OFSV3 캡처는 다른 브로커/계좌 가능성 |
| Python | 3.14.6 |

## 실행

```bash
# 테스트 (pytest 게이트: 통과 없이는 커밋 금지 관행)
python -m pytest

# 성과 주장 회계 감사 리포트 재생성 (plan §2.3 숫자를 fixture로 사용)
python scripts/run_claim_audit.py
```

## MT5 가상 거래 실행

기본값은 영상 코드 기반 `REEL_BREAKOUT`이다. 기존 설정 파일로 이전 실험을 반복할 때는
`InpProfile=PHASE8H_TREND`를 선택한다. 바스켓까지 대조할 때는 Strategy Tester에서
`mql5/Presets/ReelGridReplay.set`을 불러온다. [재현 규칙과 미확정값](research/reel_reconstruction.md)

1. MT5 데이터 폴더의 `MQL5/Experts/OFSv3/`에 `mql5/PaperTrading.mq5`와
   `mql5/Include/` 폴더를 복사한다. MetaEditor에서 EA를 컴파일한다.
2. Strategy Tester에서 실제 브로커 심볼(예: XM의 GOLD)과 입력 `InpSymbol`을 맞춘다.
   기본 주기는 M15이며 입력과 차트·Tester 주기가 같아야 한다. `InpDryRun=true`를 사용한다.
   체결 순서 검증은 같은 서버의 실제 틱 기반 모드를 사용한다. EA의 가상 체결은 CSV에 기록된다.
3. Journal에서 로그 파일명을 확인한다. 터미널에서는 해당 데이터 폴더의
   `MQL5/Files/OFSV3/Logs`에, Tester에서는 실행 에이전트의 `MQL5/Files` 샌드박스 아래에 저장된다.

```bash
python scripts/paper_trading_reporter.py --log-file path/to/paper_GOLD_run.csv --summary-only
```

확정봉 종가를 그 이전 N봉의 고저 범위와 비교한다. 현재 봉 첫 틱이 평가 시점이고
EA를 장중에 붙였으면 다음 봉부터 평가한다. 활성 가상 포지션의 보호 주문은 각 틱의
Bid/Ask로 판단한다. Phase 8h 프로필에서 최소 로트를 유지할 수 없으면 TP1 분할을 건너뛰고 TP2에서 잔량을
청산한다. 모델은 계좌 통화 기준 초기 자본·왕복 수수료와 서버 자정의 평일 points 스왑을
사용한다. 수요일 3배가 기본이며 계좌·심볼의 실제 비용과 별도로 대조해야 한다.
전략의 상태와 티켓은 실행 단위로 관리된다. 재시작하면 새 가상 계좌와 새 CSV가 시작된다.

리포터는 신호와 진입이 연결되고 수량이 모두 청산된 가상 포지션을 집계한다. 스프레드
평균은 봉별 스냅샷 기반이고 표시 지연·슬리피지는 가상 체결 모델의 값이다.
같은 기간·전략·통화의 백테스트와 이벤트별 편차가 검증될 때까지 게이트 ④는 미확정이다.
기존 CSV는 새 이벤트 형식과 달라 새 실행 파일을 사용한다.

## 구조 (설계 D1 "Smaller arrangement" 배치)

- `src/data/` — loader+normalizer+quality_checks 통합 1모듈 (Phase 4)
- `src/signals/`, `src/risk/`, `src/execution/`, `src/backtest/` — 각 1모듈 (Phase 5)
- `src/analytics/` — performance + metrics 1패키지 (Phase 2~)
- `config/research.yaml` — 전략·리스크·실행 설정 단일 YAML
- `mql5/Include/` — 가상 체결 엔진, 영상 규칙, CSV 기록
- `pine/` — Overlay + Strategy 2개 (Phase 6, 게이트 후)

## 통과 판정 (설계 Success Criteria ①~⑤ — 단일 하드 게이트)

① OOS 비용 차감 기대값 > 0 · ② PF ≥ 1.2(극소수 거래 집중 없음) · ③ 비용 2배 스트레스에서
계좌 붕괴·무제한 노출 없음 · ④ paper 단계 백테스트-실시간 차이 설명 가능 · ⑤ 전 단계 live
주문 비활성 확인 테스트 통과. (탐색 우선순위: Equity MDD ≤ 10% — 미달은 실패가 아닌 열화 신호)

**OFSV3 원본과의 parity는 완료 조건이 아니며, 실패로도 간주하지 않는다** — 화면 숫자의
내부 모순으로 parity는 원천 검증 불가능 (설계 EUREKA, `research/performance_claim_audit.md`).
