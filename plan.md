# HUGA_RUX / OFSV3 관찰 기반 역설계 프로젝트 계획서

- 문서 버전: 1.0
- 작성일: 2026-11-24
- 목적: AI 에이전트가 이 문서만으로 조사·설계·구현·검증 작업을 순서대로 수행할 수 있도록 작업 범위와 완료 기준을 정의한다.
- 프로젝트 성격: **공개된 화면과 사용자가 제공한 캡처에서 관찰 가능한 행동을 바탕으로 한 독립적인 연구용 재구현**
- 금지되는 목표: 비공개 원본 코드 탈취, 계정 무단 접근, 인증 우회, 사설 자료 무단 수집, 실제 계좌 무단 주문

---

## 0. 에이전트에게 전달하는 최우선 지시

당신은 이 프로젝트의 리서치 리드이자 퀀트 개발자다. 목표는 Instagram 계정 `@huga_rux`가 소개한 `OFSV3`의 수익을 재현한다고 주장하는 것이 아니다. 사용자가 제공한 이미지·게시물에 드러난 단서를 증거 수준별로 정리하고, 가능한 매매·주문·위험관리 구조를 독립적으로 모델링한 뒤, 과거 데이터와 모의 환경에서 검증 가능한 시스템을 만드는 것이다.

다음 원칙을 모든 단계에서 지킨다.

1. **관찰 사실, 작성자의 주장, 우리의 추정, 검증 결과를 분리**한다. 모든 핵심 주장에는 `OBSERVED`, `CLAIMED`, `INFERRED`, `UNKNOWN`, `TESTED` 중 하나의 상태를 붙인다.
2. 정보가 없는 지표 공식, 파라미터, 로트 계산법, 헤지 규칙을 임의로 “OFSV3의 실제 로직”이라고 만들지 않는다. 검증 가능한 대안 가설로만 구현한다.
3. `MetaTrader 4/5` 및 `TradingView → MT5` 연동은 아직 확정되지 않았다. 우선순위는 **MT5 계열일 가능성이 높다는 가설 검증**이며, Pine Script 코드가 영상에 나타났다는 사실만으로 TradingView가 실거래 신호를 보냈다고 결론 내리지 않는다.
4. 실제 주문은 기본적으로 완전히 비활성화한다. 백테스트, 리플레이, 데모/페이퍼 트레이딩까지만 자동 실행한다. 실계좌 주문 기능은 별도 승인 전까지 구현하더라도 잠금 상태로 둔다.
5. 수수료가 0이라는 표시가 있어도 스프레드, 슬리피지, 스왑, 체결 지연, 시장충격을 비용으로 검토한다.
6. 성과는 입출금 조정 수익률과 계좌 Equity 기준 낙폭으로 계산한다. Balance만으로 MDD를 계산하지 않는다.
7. 소스코드, 테스트 데이터, 설정, 실행 로그, 리포트를 재현 가능하게 보관한다. 원본 데이터는 임의 수정하지 않는다.
8. 사용자가 제공한 캡처 및 공개 게시물만 분석 대상으로 삼는다. 로그인 세션 탈취, 비공개 계정 수집, 유료 EA 역컴파일, 브로커나 계정에 대한 무단 접근은 하지 않는다.
9. 각 단계의 산출물과 완료 조건을 충족한 후 다음 단계로 이동한다. 실패하거나 정보가 부족하면 그 사실을 기록하고, 근거 없는 수치로 빈칸을 채우지 않는다.
10. 문서에 기록한 결과만으로 수익을 보장하거나 투자 추천을 하지 않는다.

---

## 1. 프로젝트 목표와 완료 정의

### 1.1 최종 목표

다음 네 가지를 분리하여 달성한다.

- **Evidence reconstruction:** 사용자가 제공한 Reel/게시물 캡처에서 플랫폼, 종목, 시간봉, 주문 방식, 거래 결과 표시, 로트 범위, DD 표현을 증거화한다.
- **Strategy hypothesis reconstruction:** `AutoTrend`, `Breakout Long/Short`, `Volume Search`, `Volatility Filter`, `AutoLot`, `Hedge Style`, 경제지표 회피, 거래시간 제한에 대한 가능한 규칙을 가설로 정리한다.
- **Independent implementation:** Pine Script 시각화/신호 프로토타입, Python 연구·백테스트 엔진, 필요 시 MQL5 Expert Advisor(EA) 프로토타입을 만든다.
- **Robust validation:** 브로커별 XAUUSD 데이터, 현실적인 비용, 실시간과 과거 데이터의 차이, 워크포워드 및 페이퍼 트레이딩을 포함해 성과와 위험을 평가한다.

### 1.2 완료(Definition of Done)

프로젝트는 다음 조건을 모두 충족해야 완료로 판정한다.

1. 캡처에서 읽을 수 있는 사실과 모호한 숫자가 Evidence Ledger에 정리되어 있다.
2. 원금·잔액·입출금·표시 수익·일별 스냅샷 사이의 회계적 일관성을 검증했고, 일치하지 않는 부분은 미해결로 표시했다.
3. 전략 가설마다 근거, 반증 조건, 파라미터, 구현 위치, 테스트가 연결되어 있다.
4. 최소 3개의 기준 전략(예: 무전략/단순 추세/단순 돌파)과 후보 전략을 동일한 데이터·비용 조건에서 비교했다.
5. 백테스트는 가능한 경우 브로커 제공 실제 틱(Real Ticks)을 사용하고, 데이터 출처·기간·결측·스프레드 처리법을 기록했다.
6. 입출금 조정 수익률, Equity MDD, 거래 수, Profit Factor, 평균 손익, 기대값, 노출·마진 지표를 산출했다.
7. 과최적화 통제를 위해 훈련/검증/아웃오브샘플 구간과 워크포워드 검증을 수행했다.
8. Pine Script와 MQL5/Python 사이의 신호 차이를 테스트하거나, 아직 연결하지 않았다면 그 이유와 인터페이스를 문서화했다.
9. 기본 설정에서 실주문이 불가능하고, 위험 한도 초과 시 거래를 거부하는 테스트가 통과했다.
10. `README.md`, 설치·실행 가이드, 설정 예시, 테스트 리포트, 한계 및 미해결 이슈가 완성되어 있다.
11. 결과물은 “OFSV3 원본 복제”가 아니라 “공개 관찰 기반 독립 연구 구현”으로 명확하게 표기되어 있다.

**완료로 간주하지 않는 것:** 차트에 매수/매도 화살표를 그리는 것, 몇 일의 수익 화면과 유사한 숫자를 만드는 것, 최적화 데이터에서만 높은 수익률을 보이는 것, 데모 계좌의 짧은 수익만으로 전략을 검증했다고 주장하는 것.

---

## 2. 분석 대상과 관찰 증거

### 2.1 제공 자료

사용자가 제공한 자료는 다음 두 종류다.

- 계정 `@huga_rux`의 OFSV3 소개 게시물 캡처(일본어 본문)
- 동일 계정의 Reel 화면 캡처 여러 장: XAUUSD 차트, 주문/거래 내역, 자본금과 DD 및 결과 금액 오버레이, Pine Script로 보이는 코드 화면

에이전트는 현재 대화에 첨부된 이미지를 직접 열어 확인한다. 파일이 작업 환경에 마운트되어 있으면 원본을 사용하고, 없으면 사용자에게 파일 재업로드를 요청한다. 이전 대화의 설명만으로 이미지의 세부 숫자를 확정하지 않는다.

### 2.2 관찰된 내용(Evidence Ledger 초안)

| ID | 내용 | 상태 | 신뢰도 | 비고 |
|---|---|---|---|---|
| E-001 | 차트에 `XAUUSD`가 표시됨 | OBSERVED | 높음 | 금/달러 CFD 또는 브로커 심볼로 보임. 상품 사양은 브로커별 확인 필요 |
| E-002 | 차트 시간봉에 `M15`가 표시됨 | OBSERVED | 높음 | 최소 한 화면이 15분봉이라는 의미 |
| E-003 | 거래 목록에 XAUUSD Buy/Sell 및 lot 값이 표시됨 | OBSERVED | 높음 | 개별 거래의 일부 행이 캡처됨 |
| E-004 | 주문 목록에 `0.01`, `0.02`, `0.03`, `0.05`, `0.1`, `0.3`, `0.4`, `0.5` 등 다양한 수량이 보임 | OBSERVED | 중간 | 캡처 화질·부분 잘림으로 전체 거래 수량을 확정하지 않음 |
| E-005 | 일부 오버레이에 `AutoLot 0.01~10`으로 표시됨 | CLAIMED | 중간 | 자동 로트 기능과 표시 범위 주장. 실제 최대 주문이 10 lot인지 별도 검증 필요 |
| E-006 | `両建て`라는 일본어 표현이 표시됨 | CLAIMED | 높음 | 일반적으로 양방향 포지션/헤지 운용을 의미. 구체적 포지션 규칙은 불명 |
| E-007 | `AutoTrend`, `指標避け`가 표시됨 | CLAIMED | 중간 | 자동 추세 운용 및 주요 경제지표 회피로 해석 가능. 실제 시간/필터 규칙은 미상 |
| E-008 | 일별 오버레이에 `Max DD 16%`, `27%`, `18%`, `9%`, `29%`가 각각 표시됨 | CLAIMED | 중간 | DD의 산식·기간·Balance/Equity 기준 미상 |
| E-009 | 차트 위에 `Breakout Long`, `Breakout Short`, `BO_S_X`, `BO_L_X` 등 라벨이 나타남 | OBSERVED | 높음 | 신호 라벨로 보이나 실제 진입 조건과 청산 규칙은 알 수 없음 |
| E-010 | 영상 장면에 `line.new`, `label.new`, `array.push`, `extend.right`, `color.red` 등 코드 조각이 나타남 | OBSERVED | 높음 | Pine Script 문법과 일치. 시각화 코드인지 실제 전략 코드인지 미상 |
| E-011 | 플랫폼 화면이 MetaTrader 모바일과 유사함 | INFERRED | 높음 | MetaTrader 모바일에서 차트·주문·거래내역을 확인할 수 있음. MT4/MT5 구분은 미확정 |
| E-012 | `TradingView/Pine Script → MT5 EA` 구조로 연결되어 있을 가능성 | INFERRED | 낮음 | 두 유형의 화면/코드가 영상에 함께 보일 뿐 실제 연동은 증명되지 않음 |
| E-013 | 게시물 설명에 Volume Search와 Volatility Filter가 내장되어 있다고 기재됨 | CLAIMED | 중간 | 데이터 정의, 계산식, 파라미터 미상 |
| E-014 | 자동 랏, 헤지 스타일, 다음 날 수익금 운용, 주문 분산 및 급변동 시 신규 주문 억제가 설명됨 | CLAIMED | 중간 | 실제 설정 및 실행 로그로 검증 필요 |
| E-015 | 게시물 댓글에 수수료가 없다고 답변한 내용이 보임 | CLAIMED | 중간 | Commission=0을 뜻할 수 있으나 Spread/Swap/Slippage=0을 뜻하지 않음 |
| E-016 | 오버레이에 원금 `95万円`, `$6,000`이 표시됨 | CLAIMED | 중간 | 동일한 시작 원금을 나타낸다는 주장으로 보임. 계좌 원본 명세 확인 전 미검증 |
| E-017 | 다른 Reel 장면에 `¥8,838,947 ($55,762)`가 표시됨 | CLAIMED | 중간 | 최종 잔액인지, 수익 누계인지, 별도 계좌/기간인지 미상 |

모든 증거는 `evidence/ledger.csv` 또는 `evidence/ledger.md`에 원문, 파일명, 화면 위치, 관찰 일자, OCR/수동 판독 여부와 함께 기록한다.

### 2.3 수치 해석 시 반드시 지킬 사항

화면에 표시된 다음 숫자는 우선 원문 주장으로만 기록한다.

- 시작 자본으로 표시된 금액: `¥950,000` 및 `$6,000`
- 1일 차: `¥2,241,835`, Max DD 16%
- 2일 차: `¥1,689,738`, Max DD 27%
- 3일 차: `¥246,011`, Max DD 18%
- 4일 차: `¥2,095,529`, Max DD 9%
- 5일 차: `¥2,565,834`, Max DD 29%
- 별도 최종 장면: `¥8,838,947` 및 `$55,762`

**중요한 회계 불일치:** 위 일별 표시 금액이 동일 계좌의 일별 잔액이라고 가정하면 3일 차 `¥246,011`은 시작 원금 `¥950,000`보다 약 74.1% 낮다. 같은 계좌의 동일한 시점/기준 금액인데 Max DD가 18%라면 수치가 서로 맞지 않을 수 있다. 따라서 이 값들을 임의로 하나의 Equity Curve로 연결하지 않는다.

`¥950,000 → ¥8,838,947`가 동일 계좌의 입출금 없는 시작·종료 Equity라고 **가정할 때만** 약 9.30배, 누적 수익률 약 +830.4%가 계산된다. 달러 표기 `$6,000 → $55,762`를 기준으로 하면 약 9.29배, +829.4%다. 이 계산은 게시물의 주장이 맞다는 뜻이 아니며, 기간·입출금·계좌 연속성·미실현손익이 검증되지 않았다.

DD가 고점 대비 Equity 낙폭을 뜻하고 실제 29%라면 손실 이후 이전 고점을 회복하기 위해 필요한 수익률은 약 40.8%다. 단, DD 산식이 불명확하므로 이 역시 조건부 수학 설명으로만 사용한다.

### 2.4 이미지의 인터페이스 판별

MetaTrader 5 공식 모바일 도움말에는 차트·주문·거래내역 기능이 있으며, iPhone 거래내역은 Orders/Deals/Positions 뷰와 심볼·유형·수량·체결가·손익·시간·Swap·Commission 등의 필드를 제공한다고 설명되어 있다. 캡처의 메뉴 및 거래내역과 유사하지만 MT5임을 확정하는 고유 표식은 현재 확인되지 않았다.

따라서 초기 보고서의 플랫폼 결론은 다음처럼 표기한다.

- `MetaTrader 계열 모바일 앱`: 유력 가설
- `MT5`: 유력하지만 미확정
- `MT4`: 배제하지 않음
- `TradingView Pine Script가 실거래 신호를 제공`: 미확인 가설

---

## 3. 역설계 범위와 제외 범위

### 3.1 조사할 기능

1. **AutoTrend:** 추세 판단과 방향 필터
2. **Breakout Long/Short:** 돌파 신호 생성
3. **Volume Search:** 거래량/틱 볼륨/거래 활동 필터
4. **Volatility Filter:** 변동성 급등 시 거래 제한
5. **AutoLot:** 계좌 크기·손절 거리·위험 예산에 따른 주문량 결정
6. **Hedge Style / 両建て:** 양방향 포지션을 허용하거나 사용하는 조건
7. **Order Management:** 주문 분할, 추가 진입, 부분 청산, 포지션 상한
8. **News Avoidance / 指標避け:** 주요 경제지표 전후 신규 거래 제한
9. **Session Window:** 게시물에 언급된 09:00~23:00 또는 09:00~25:00 표기의 시간대 및 실제 운용 시간 확인
10. **Risk Management:** DD, 일일 손실, 마진, 스왑, 주문 거부 및 긴급 정지

### 3.2 제외 또는 보류

- 비공개 OFSV3 원본 소스코드의 복제 또는 추출
- 계정의 실제 수익을 독립적으로 인증하지 못한 상태에서 “수익률 재현” 주장
- 브로커·계좌 로그인 정보의 수집/저장
- 실거래 자동주문 및 레버리지 확대
- Martingale, Grid, 무제한 물타기, 손실 만회형 랏 증액을 기본 전략으로 사용하는 것
- 데이터가 없는 지표를 “OFSV3와 동일”하다고 선언하는 것

---

## 4. 기술 방향 및 아키텍처

### 4.1 기본 원칙: 연구 코어와 플랫폼 어댑터 분리

전략 로직과 주문 실행을 한 덩어리로 만들지 않는다. 먼저 Python에서 전략 가설·계산·백테스트를 재현 가능하게 만든 다음, 확정된 규칙을 Pine Script 및/또는 MQL5로 옮긴다.

```text
Broker / Market Data
        │
        ▼
Data Normalizer ──────── Economic Calendar / News Windows
        │                               │
        ▼                               ▼
Market Regime Detector ◄──── Volatility / Volume Features
        │
        ▼
Signal Engine (Breakout / Trend Hypotheses)
        │
        ▼
Risk Engine (AutoLot / Exposure / DD / Margin / Session)
        │
        ▼
Execution Simulator ─────────────── Backtest & Reports
        │
        ├── Python Research Adapter
        ├── Pine Script Visual/Signal Adapter (optional)
        └── MQL5 EA Adapter (demo/paper only by default)
```

### 4.2 권장 구현 순서

**1순위: Python 연구 코어**

- 가격/틱 데이터 정규화
- 지표와 레짐 계산
- 신호 가설 구현
- 주문·체결 시뮬레이션
- 위험관리 및 성과 분석
- 데이터/설정/결과 재현

**2순위: Pine Script v6 프로토타입**

- 차트에 추세, 돌파 후보, Volume/Volatility 필터 상태 표시
- `Breakout Long`, `Breakout Short` 표식
- 바 마감 기준 신호와 인트라바 신호 구분
- 시각화와 전략 시뮬레이션을 명확히 분리
- Pine의 `line.new`, `label.new`, `array.push`는 도형·라벨 표시 구현에도 사용될 수 있으므로, 그 함수의 존재가 매매 알고리즘을 의미하지 않는다고 기록

**3순위: MQL5 EA 프로토타입**

- Python에서 고정된 신호 정의만 구현
- 기본 실행 모드 `DRY_RUN=true`
- 모든 주문 요청은 Risk Engine의 승인 필요
- 기본적으로 실제 주문 함수가 호출되지 않도록 빌드/설정 가드 적용
- MetaTrader 5 Strategy Tester의 실제 틱 테스트가 가능한 환경에서 검증

**4순위: 연결 방식은 증거와 요구사항에 따라 결정**

가능한 구조는 별도 비교한다.

- Native MQL5 EA: 신호와 체결을 MT5 안에서 처리. 연결 장애가 적고 브로커의 주문 사양에 직접 접근 가능.
- TradingView → Webhook → Bridge → MT5: Pine 신호를 외부 전달. 네트워크 지연·중복 메시지·보안·Alert 상태 관리가 추가됨.
- Python → MT5 API/EA: 연구 코어와 실행 어댑터를 연결. 런타임 운영 복잡성 및 실패 처리를 설계해야 함.

실제 OFSV3가 어느 구조인지 확인되기 전에는 하나를 원본 구조라고 단정하지 않는다.

### 4.3 Pine Script와 실시간 신호 주의점

TradingView 공식 문서는 전략 Alert가 `alert()` 호출 또는 주문 체결 이벤트를 기반으로 발생할 수 있다고 설명한다. 또한 미확정 실시간 봉의 OHLC/거래량 값은 바뀔 수 있고, `barstate.isconfirmed` 같은 확인된 바 사용이 repainting 방지에 도움이 된다고 설명한다.

따라서 모든 신호에는 다음 메타데이터를 붙인다.

- `signal_time`
- `bar_time`
- `timeframe`
- `confirmed_bar` (true/false)
- `signal_type`
- `signal_id` (중복 실행 방지)
- `strategy_version`
- `symbol`
- `source_feed`

실시간 봉의 신호와 마감 봉 확정 신호를 섞어 성과를 계산하지 않는다. Webhook을 쓸 경우 인증·재전송·중복 처리·로그를 설계하고 계정 비밀번호나 API 자격증명을 메시지에 넣지 않는다.

---

## 5. 전략 가설 등록부

아래는 OFSV3의 실제 공식이 아니라 공개 설명에 근거해 실험할 후보 가설이다. 각 가설은 독립적으로 구현·검증하고, 성과가 나쁘면 기각할 수 있어야 한다.

| ID | 기능 단서 | 테스트 가능한 가설 | 필요한 데이터 | 반증/실패 조건 |
|---|---|---|---|---|
| H-01 | M15, Breakout Long/Short | 최근 N봉 고가/저가 돌파 후 진입 | M15 OHLC 또는 틱 | 비용 반영 후 기대값 ≤ 0, OOS 성과 소멸 |
| H-02 | AutoTrend | 장기 이동평균/기울기/시장 구조로 방향 필터 | M15 및 상위 시간봉 | 추세 필터가 기준 전략보다 OOS 성과를 개선하지 못함 |
| H-03 | Volume Search | 틱 볼륨 또는 거래 활동이 최근 기준 대비 증가할 때만 신호 허용 | 브로커 tick volume; 가능하면 COMEX 선물 거래량 | 볼륨 필터가 OOS 성과·낙폭·비용을 개선하지 못함 |
| H-04 | Volatility Filter | ATR/실현 변동성이 임계치 초과 시 신규 진입 제한 | 틱/OHLC | 급변동 제한이 손실만 줄이는 대신 기대수익을 과도하게 훼손하거나 OOS에서 불안정 |
| H-05 | 指標避け | 주요 경제지표 전후 정해진 시간 신규 진입 금지 | 일정·타임존·가격 | 일정 회피가 거래 비용 포함 결과에서 개선이 없음 |
| H-06 | AutoLot 0.01~10 | 고정 계좌 위험 예산과 손절거리로 수량 계산 후 브로커 lot step으로 내림 | Equity, tick value, contract size, SL distance | 의도된 위험한도를 초과하거나 계좌/브로커 사양에 따라 왜곡 |
| H-07 | 両建て / Hedge Style | 반대 포지션을 허용하는 계좌에서 총/순노출 한도 내 헤지 | 주문/Deal/Position 데이터, 계정 모드 | 헤지가 비용만 늘리거나 손실을 고착하고 OOS 효용이 없음 |
| H-08 | 주문 분산 | 목표 수량을 여러 작은 주문으로 분할 | Tick/Depth/체결 로그 | 체결비용·슬리피지가 감소하지 않거나 더 악화 |
| H-09 | 세션 운용 | 특정 로컬/브로커 서버 시간대에만 거래 | 타임스탬프/세션 | 시간대 효과가 데이터 구간 변경 시 사라짐 |
| H-10 | 수익금 재투자 | 이익 발생 후 다음 거래일 위험예산을 재조정 | 입출금 조정 Equity | 단순 Compounding이 DD 또는 손실꼬리를 악화 |

### 5.1 초기 베이스라인

후보 알고리즘에 앞서 다음 대조군을 만든다.

1. No-trade baseline: 데이터 및 성과 계산 파이프라인 검증
2. Buy-and-hold 또는 방향성 노출 기준: 거래비용·가격 데이터 기준 비교용 (XAUUSD의 적합성은 주의)
3. 단순 이동평균 추세 전략
4. 단순 N-bar breakout 전략
5. H-01부터 H-10까지 기능을 하나씩 추가한 ablation 실험

복합 전략 하나를 처음부터 최적화하지 않는다. 어떤 모듈이 성과를 개선했는지 분리할 수 있어야 한다.

---

## 6. 데이터 요구사항 및 품질 기준

### 6.1 필수 데이터

- XAUUSD Bid/Ask tick (가능하면 브로커 원본)
- M1 및 M15 OHLC
- tick volume 및 real volume 제공 여부
- historical spread 또는 tick 기반 spread 재구성
- 계약 크기, 최소 lot, lot step, 최대 lot
- tick size, tick value, digits, stops level, freeze level
- commission, swap long/short, triple swap day
- margin requirement, leverage, margin call/stop-out 수준
- broker/server timezone, DST 규칙, 세션별 거래 가능 시간
- 경제지표 발표 일정과 실제 발표 시각(타임존 포함)

### 6.2 XAUUSD 데이터 관련 주의

XAUUSD는 브로커별 CFD/현물 호가 피드가 다를 수 있다. 하나의 브로커에서 만든 신호와 다른 브로커의 체결 결과가 달라질 수 있으므로, 모든 리포트에 데이터 공급자·심볼 사양·기간을 기록한다.

거래량 필터에 사용하는 `Volume`이 중앙화된 실제 거래량인지, 브로커 틱 발생 횟수인지 반드시 구분한다. XAUUSD OTC/CFD의 브로커 tick volume을 글로벌 전체 거래량으로 취급하지 않는다. COMEX 선물 거래량을 사용할 경우 XAUUSD 현물/CFD 가격과 시간·상품 차이를 별도 정합한다.

### 6.3 데이터 수용 기준

- 타임스탬프 중복/역전/누락 점검
- Bid가 Ask보다 큰 비정상 tick 탐지
- 0 또는 비정상 spread 처리 기록
- 시장 휴장/브로커 세션 차이 구분
- 갑작스러운 가격 점프를 데이터 오류와 실제 이벤트로 분리
- 시간대는 UTC로 정규화하고 원래 브로커 시간도 보존
- 원본은 read-only로 보관하고 정제본 생성 기록을 남김
- 테스트 시작 전에 train/validation/test 구간을 고정

---

## 7. 계좌·체결 회계 및 성과 계산

### 7.1 필요한 계좌 자료

스크린샷만으로 성과 인증을 하지 않는다. 가능하면 MetaTrader에서 다음 자료를 CSV/HTML 리포트로 내보낸다.

- Account currency
- Start/end timestamp
- Starting balance/equity
- Deposits and withdrawals
- Closed deals and open positions
- Profit, commission, swap, fee
- Floating P/L over time (가능하면 tick/분 단위 Equity curve)
- Margin, Free Margin, Margin Level
- Order/Deal/Position ticket IDs

MetaTrader 5 History의 Orders, Deals, Positions는 서로 다른 집계 단위이므로 중복 계산하지 않는다. 특히 부분 청산 또는 한 주문의 다중 Deal을 고려한다.

### 7.2 성과 지표 정의

- **Balance:** 확정된 거래 손익을 반영한 잔액
- **Equity:** Balance + 현재 미실현 손익(및 플랫폼이 반영하는 비용)
- **Net P/L:** 거래손익 - commission - swap - fee +/− 기타 조정
- **Deposit-adjusted return:** 입출금 효과를 제거한 투자 성과
- **TWRR:** 기간별 시간가중 수익률
- **XIRR:** 날짜별 실제 현금흐름을 반영한 투자자 수익률
- **MDD:** Equity 고점 대비 이후 최저점의 최대 낙폭
- **Recovery factor:** 순이익 / 최대 낙폭(정의와 분모 명시)
- **Profit Factor:** 총 이익 거래금액 / 총 손실 거래금액의 절댓값
- **Expectancy:** 거래당 기대 손익(수수료/스왑 포함)
- **Exposure:** gross/net lot, 계약 명목가치 및 위험금액
- **Margin Level:** Equity / Used Margin × 100 (플랫폼 정의와 일치 여부 확인)

MDD는 Balance 기준과 Equity 기준을 나란히 보여줄 수 있으나, 주 평가값은 미실현 손실을 포함하는 Equity MDD로 한다. DD가 퍼센트인지 통화금액인지, intraday인지 일말 기준인지 명시한다.

### 7.3 원금/성과 게시물 검증 절차

1. `¥950,000`과 `$6,000`이 같은 자본금 표현인지 환산 시점과 계좌 통화 확인
2. 시작일 및 종료일 확정
3. 해당 기간의 모든 입금/출금 반영
4. `¥8,838,947`과 `$55,762`가 Balance, Equity, profit, payout 중 무엇인지 확인
5. 1~5일 차 금액이 같은 계좌·같은 통화·같은 기준인지 확인
6. DD 수치와 계좌 Equity 시계열을 대조
7. 거래내역 합계와 계좌 잔액 변동이 일치하는지 확인
8. 스크린샷의 숫자가 실제 브로커 보고서 및 제3자 모니터링 서비스와 맞는지 확인

자료가 없으면 성과 표는 `unverified social-media claim`으로 남긴다.

---

## 8. 위험관리 설계

이 프로젝트의 우선순위는 수익 극대화가 아니라 계좌 생존과 손실 제한이다. 아래는 초기 연구 안전 기준이며, OFSV3가 이 기준을 사용한다는 뜻은 아니다.

### 8.1 기본 안전값(초기 연구용)

| 통제 | 초기 설정 | 동작 |
|---|---:|---|
| 실제 주문 허용 | OFF | 기본값에서 브로커 주문 전송 금지 |
| 거래당 위험 예산 | Equity의 0.25% 이하 | 손절 가격 기반 lot 계산 |
| 일일 손실 정지 | 시작일 Equity 대비 -1.0% | 신규 진입 차단, 필요 시 위험 축소 |
| 전략 전체 DD 정지 | 고점 Equity 대비 -5% | 거래 중지 및 원인 조사 |
| 동시 gross exposure | 사전 제한 | 총 lot/명목 노출 상한을 강제 |
| 순방향 노출 | 사전 제한 | Buy-Sell 순노출을 별도 관리 |
| 스프레드 | 학습 구간 상위 분위수 기반 제한 | 비정상 확대 시 진입 차단 |
| 체결 편차 | 설정된 최대 slippage 초과 시 취소/재검토 | 사후 편차도 기록 |
| 뉴스 차단 | 초기에는 주요 고위험 지표 전후 15~30분 실험 | 캘린더 데이터에 따라 조정 |
| 손실 후 lot 증액 | OFF | Martingale 금지 |
| 무제한 grid/averaging | OFF | 누적 포지션·최악 손실 한도 적용 |

거래당 0.25%, 일일 1%, 전체 DD 5%는 연구용 보수 출발값이다. 사용자의 실제 자산/재무 상황에 맞춘 개인 투자 권고가 아니다. 테스트 결과가 나쁘면 위험 한도를 높이지 말고 전략을 기각하거나 개선한다.

### 8.2 AutoLot 사양

AutoLot은 무조건 잔액에 비례해 lot을 키우는 기능으로 구현하지 않는다. 우선 위험 예산 기반 산식을 사용한다.

```text
risk_cash = account_equity * risk_fraction
loss_per_lot = abs(entry_price - stop_price) converted to account currency
                + estimated_commission_per_lot
                + estimated_slippage_cost_per_lot
raw_lot = risk_cash / loss_per_lot
normalized_lot = floor_to_broker_volume_step(raw_lot)
lot = clamp(normalized_lot, broker_min_lot, configured_max_lot)
```

단, 손절이 정의되지 않은 전략은 손실액을 계산할 수 없으므로 기본적으로 주문을 거부한다. `0.01~10`은 게시물에 표시된 범위일 뿐, 우리 구현의 기본 범위가 아니다. 브로커 계약 사양·계좌 마진·리스크 한도에 따라 훨씬 작은 한도를 사용한다.

### 8.3 Hedge Style 사양

다음 운영 모드를 별개의 실험으로 구현한다.

- `NETTING`: 심볼 단일 순포지션
- `HEDGING`: 동일 심볼의 Buy/Sell 포지션을 각각 보유할 수 있음
- `PARTIAL_HEDGE`: 기존 노출의 일부만 반대 포지션으로 상쇄
- `NO_HEDGE`: 항상 단일 방향만 허용

각 모드는 gross exposure, net exposure, margin, spread, swap 및 청산 시나리오를 보고한다. 헤지는 손실 제거가 아니라 노출 구조 변경이며 비용·마진·손실 고착을 초래할 수 있다.

---

## 9. 구현 단계(Phase Plan)

### Phase 0 — 작업공간 및 증거 인벤토리

**작업**
- 현재 저장소/폴더 구조 탐색
- 기존 코드, 환경, 테스트, 설정 파일을 먼저 보존
- 사용자 첨부 이미지 및 Reel 영상 파일을 인벤토리화
- 원본 이미지 해상도 확대 및 중요한 문구 수동 판독
- Evidence Ledger 생성

**산출물**
- `evidence/manifest.csv`
- `evidence/ledger.md`
- `evidence/ledger.csv`
- `evidence/ambiguous_values.md`

**완료 기준**
- 모든 관찰 문구에 파일/화면 출처가 연결됨
- 판독 불가 숫자를 추정으로 확정하지 않음

### Phase 1 — 플랫폼·계좌·거래 내역 판별

**작업**
- MetaTrader mobile UI와 캡처의 화면 레이아웃 비교
- MT4/MT5 식별 단서 찾기(탭명, 버전, 서버, 주문/Deal 구조)
- 차트 표시 정보(M15, XAUUSD) 판독
- 거래 기록의 lot, price, time, profit, swap, commission 등을 가능한 범위에서 추출
- Pine Script 코드 조각을 OCR/수동 판독하고 문법 범위 확인

**산출물**
- `research/platform_identification.md`
- `research/screenshot_trade_extraction.csv`
- `research/pine_snippet_notes.md`

**완료 기준**
- 플랫폼 결론에 신뢰도와 근거가 붙음
- Pine Script 화면이 신호 계산부인지 시각화부인지 확정하지 못하면 UNKNOWN으로 남음

### Phase 2 — 성과 수치와 계좌 회계 대조

**작업**
- 화면상 초기 자본/일별 금액/최종 금액/Max DD를 표로 저장
- 동일 계좌 여부, 시간, 통화, 입출금, Balance/Equity 기준 확인
- 가능한 경우 원본 MT report와 대조
- XIRR, TWRR, Equity MDD 계산 모듈 구현

**산출물**
- `research/performance_claim_audit.md`
- `src/analytics/performance.py`
- `tests/test_performance.py`

**완료 기준**
- 산출 수치에 입력 데이터 출처와 수식이 남음
- 원본 계좌 내역이 없으면 성과를 미검증으로 표시

### Phase 3 — 전략 가설 명세서

**작업**
- H-01~H-10 각각의 신호/필터/운영 규칙 정의
- 가능한 파라미터 범위와 기본값 정의
- 미확정 항목과 대체 가설 기록
- 각 가설의 반증 조건을 사전에 정의

**산출물**
- `research/strategy_hypotheses.md`
- `config/strategy_defaults.yaml`
- `research/assumption_register.csv`

**완료 기준**
- 각 구현 규칙이 관찰 사실과 구분됨
- 파라미터 선택이 미래 데이터 참조 없이 결정됨

### Phase 4 — 데이터 수집 및 정규화

**작업**
- 사용 가능한 브로커/데이터 공급자 확인
- XAUUSD tick 및 M1/M15 데이터 확보
- 계약·마진·시간·비용 사양 수집
- 데이터 품질 보고서 생성
- 경제지표 일정 데이터 소스와 타임존 정의

**산출물**
- `data/raw/` (gitignore)
- `data/processed/`
- `src/data/loader.py`
- `src/data/normalizer.py`
- `src/data/quality_checks.py`
- `research/data_quality_report.md`

**완료 기준**
- 데이터의 소스·기간·타임존·심볼 사양이 문서화됨
- 결측, 중복, 비정상 spread 및 가격 오류 보고서가 생성됨

### Phase 5 — Python 백테스트 엔진

**작업**
- 이벤트 기반 또는 틱/바 기반 실행 시뮬레이터 구현
- Bid/Ask, spread, slippage, commission, swap, contract size, lot step, margin 반영
- 신호와 주문 실행을 분리
- Balance와 Equity를 시계열로 저장
- 거래별 상세 로그 및 일별/월별 성과 계산

**산출물**
- `src/backtest/engine.py`
- `src/backtest/execution.py`
- `src/backtest/portfolio.py`
- `src/risk/position_sizing.py`
- `src/risk/limits.py`
- `src/analytics/metrics.py`
- `tests/`

**완료 기준**
- 알려진 단순 주문 시나리오에서 손익·수수료·스왑·마진 계산 단위 테스트 통과
- 비용을 0으로 둔 결과와 비용 포함 결과를 나란히 제공
- look-ahead bias, 같은 봉 내 체결 순서 및 OHLC 불확실성 처리 방식 문서화

### Phase 6 — Pine Script v6 신호/시각화 프로토타입

**작업**
- M15 차트에서 추세 및 breakout 가설 구현
- Long/Short 신호 시각화
- Volume/Volatility filter 상태 시각화
- confirmed-bar 옵션을 기본값으로 사용
- repainting 점검 및 신호 export 형식 정의

**산출물**
- `pine/OFSV3_Research_Overlay.pine`
- `pine/OFSV3_Research_Strategy.pine` (가능한 경우)
- `research/pine_validation.md`

**완료 기준**
- 동일 입력 데이터에서 Python과 Pine 신호 날짜/방향 차이를 설명 가능
- 미확정 봉 신호와 확정 봉 신호를 혼동하지 않음
- 이 코드를 OFSV3 원본 또는 원본과 동일하다고 표기하지 않음

### Phase 7 — MQL5 EA 프로토타입

**작업**
- MQL5 EA의 `OnTick`/이벤트 처리 구조 구현
- `CTrade` 등 표준 실행 인터페이스 사용
- 계좌 모드(netting/hedging) 확인
- symbol properties를 동적으로 읽고 lot step/min/max, tick value/size, stops level 반영
- `ACCOUNT_BALANCE`, `ACCOUNT_EQUITY`, `ACCOUNT_MARGIN`, `ACCOUNT_MARGIN_FREE`, `ACCOUNT_MARGIN_LEVEL` 추적
- 거래 요청과 실제 체결 응답을 별도 로깅
- default `DRY_RUN=true`, `LIVE_TRADING_ENABLED=false`

**산출물**
- `mql5/Experts/OFSV3_Research_EA.mq5`
- `mql5/Include/SignalEngine.mqh`
- `mql5/Include/RiskEngine.mqh`
- `mql5/Include/ExecutionAdapter.mqh`
- `mql5/Include/Logger.mqh`
- `research/mql5_parity_report.md`

**완료 기준**
- EA는 기본 상태에서 실주문을 전송하지 않음
- risk limit 위반 시 주문 요청을 거부하는 자동 테스트 통과
- Python reference engine과 신호/lot calculation parity report 작성

### Phase 8 — 전략 검증과 과최적화 통제

**작업**
- 시간 순서에 따른 Train / Validation / Out-of-Sample 분리
- Walk-forward 검증
- 최소 3개 시장 레짐(추세/횡보/급변동)에 대한 성과 분해
- 파라미터 민감도 및 수수료/슬리피지 스트레스 테스트
- Monte Carlo trade reshuffle 또는 bootstrap을 통한 손익 분포 점검
- 기능별 ablation test

**산출물**
- `reports/backtest_summary.md`
- `reports/monthly_returns.csv`
- `reports/equity_curve.csv`
- `reports/trade_log.csv`
- `reports/walk_forward.md`
- `reports/cost_stress_test.md`
- `reports/ablation_results.md`

**완료 기준**
- OOS 구간의 비용 차감 후 성과를 별도로 공개
- 평균 수익률뿐 아니라 MDD, 손실 꼬리, worst day/week, 연속 손실, 마진 사용률을 함께 표시
- 유리한 구간만 선택해 보여주지 않음

### Phase 9 — 데모/페이퍼 트레이딩

**작업**
- MT5 데모 계좌 또는 모의체결 환경에서 4~8주 이상 관찰(충분한 거래 기회가 없으면 기간 연장)
- 신호 시각, 예상 체결, 실제 데모 체결, spread, slippage, latency 기록
- 중복 alert, 연결 끊김, 재시작, 주문 거부, 브로커 세션 종료 복구 시험
- Equity DD 및 위험 한도 작동 점검

**산출물**
- `reports/paper_trading_daily.csv`
- `reports/paper_trading_review.md`
- `ops/runbook.md`

**완료 기준**
- 사전 정의된 위험 정지 규칙이 모두 동작
- 백테스트와 실시간 모의체결 차이에 대한 설명이 있음
- 실패 상황에서도 실주문이 자동으로 켜지지 않음

### Phase 10 — 최종 평가 및 운영 승인 게이트

**작업**
- 모든 증거·가설·테스트 결과를 종합
- 무엇이 재현되었고 무엇이 불가능했는지 구분
- 소액 실계좌 전환 필요성은 별도의 위험 검토 문서로 제출

**산출물**
- `reports/final_research_report.md`
- `reports/limitations_and_unknowns.md`
- `ops/live_trading_gate.md`

**완료 기준**
- 사용자의 명시적 승인 없이는 실주문 기능을 활성화하지 않음
- “전략이 작동한다”는 결론은 정해진 OOS 및 페이퍼 기준을 통과했을 때만 제한적으로 사용

---

## 10. 초기 리포지토리 구조

기존 프로젝트가 있으면 기존 구조를 먼저 파악하고 아래 구성을 참고해 점진적으로 편입한다. 기존 파일을 임의 삭제하거나 덮어쓰지 않는다.

```text
ofsv3-research/
├── README.md
├── plan.md
├── pyproject.toml              # 또는 requirements.txt
├── .gitignore
├── config/
│   ├── strategy_defaults.yaml
│   ├── broker_example.yaml
│   └── risk_limits.yaml
├── evidence/
│   ├── manifest.csv
│   ├── ledger.csv
│   ├── ledger.md
│   ├── screenshots/            # 원본은 git에 올리지 않는 것을 기본으로 함
│   └── ambiguous_values.md
├── data/
│   ├── raw/                    # gitignore
│   ├── processed/              # gitignore 또는 파생 데이터 정책
│   └── samples/                # 민감정보 없는 작은 fixture만 저장
├── research/
│   ├── platform_identification.md
│   ├── performance_claim_audit.md
│   ├── strategy_hypotheses.md
│   ├── assumption_register.csv
│   ├── data_quality_report.md
│   ├── pine_validation.md
│   └── mql5_parity_report.md
├── src/
│   ├── data/
│   ├── features/
│   ├── signals/
│   ├── risk/
│   ├── execution/
│   ├── backtest/
│   └── analytics/
├── pine/
│   ├── OFSV3_Research_Overlay.pine
│   └── OFSV3_Research_Strategy.pine
├── mql5/
│   ├── Experts/
│   └── Include/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── reports/
│   ├── equity_curve.csv
│   ├── trade_log.csv
│   ├── monthly_returns.csv
│   └── final_research_report.md
└── ops/
    ├── runbook.md
    └── live_trading_gate.md
```

---

## 11. 엔지니어링 요구사항

### 11.1 설정 중심 설계

전략·리스크 설정은 코드에 하드코딩하지 말고 YAML/JSON으로 분리한다. 단, 비밀정보·계정 비밀번호·API 키는 설정 예시나 리포트에 포함하지 않는다.

예시(초기 연구 설정이며 실제 브로커/상품 사양을 채운 후 사용):

```yaml
instrument:
  requested_symbol: "XAUUSD"
  timeframe: "M15"
  broker_symbol: null          # 브로커 실심볼 확인 전까지 null
  account_currency: null

runtime:
  mode: "backtest"            # backtest | dry_run | paper
  live_trading_enabled: false
  timezone: "UTC"
  session_start: null          # 서버/현지 시간 확인 전까지 미설정
  session_end: null

risk:
  risk_per_trade_pct: 0.25
  max_daily_loss_pct: 1.0
  max_equity_drawdown_pct: 5.0
  max_open_positions: 3
  max_gross_lots: null         # 브로커 계약/마진 검증 전까지 미설정
  max_net_exposure: null
  allow_martingale: false
  allow_unbounded_grid: false

execution:
  include_spread: true
  include_slippage: true
  include_commission: true
  include_swap: true
  max_spread_points: null      # 데이터 분포 분석 후 설정
  max_slippage_points: null
  reject_if_stop_missing: true
```

### 11.2 로깅

모든 신호·주문 결정에 다음을 기록한다.

- UTC timestamp 및 broker timestamp
- strategy version / config hash
- symbol / timeframe
- signal direction 및 근거 feature
- regime / volume / volatility state
- requested lot / permitted lot / rejection reason
- Bid/Ask, spread, expected entry, actual fill
- SL/TP 및 position ticket
- commission, swap, fee, realized/unrealized P&L
- balance, equity, margin, free margin, margin level
- 연결/주문/브로커 응답 오류

### 11.3 중복과 안정성

- 각 신호에 고유 `signal_id` 부여
- 중복 Webhook/EA 이벤트는 idempotent하게 처리
- 재시작 후 기존 포지션/주문을 먼저 조회하고 상태를 복구
- 브로커 응답이 모호하면 동일 주문을 무조건 재전송하지 않고 거래내역 확인
- 데이터가 오래되었거나 타임스탬프가 어긋나면 신규 진입 중지
- 스프레드/변동성/마진 제한을 실시간으로 확인
- 오류 발생 시 안전 상태(fail closed)로 전환

---

## 12. 테스트 계획

### 12.1 단위 테스트

- lot size rounding (min/max/step)
- tick value/contract size/통화 변환
- stop distance → cash risk
- spread/slippage/commission/swap 계산
- Balance/Equity reconciliation
- deposit/withdrawal adjusted TWRR/XIRR
- MDD 계산 및 회복률
- daily loss / max DD circuit breaker
- netting / hedging position accounting
- session & timezone boundary
- news blackout window
- signal duplicate rejection

### 12.2 통합 테스트

- 데이터 로더 → feature → signal → risk → simulated execution
- partial fill / rejected order / requote / disconnect
- terminal restart with open positions
- broker symbol with suffix (예: `XAUUSD.a`, `GOLD`) 대응
- DST 전환 및 서버 시간대 변경
- spread spike 및 gap 이벤트

### 12.3 백테스트 검증

- MT5 tester에서 사용 가능한 경우 real ticks 사용
- tick data가 없을 때 OHLC 기반 결과의 한계를 기록
- 테스트 비용 0, 정상 비용, 스트레스 비용 세 가지 비교
- 진입 신호가 바 마감 이후에만 유효한지 확인
- 룩어헤드/리페인트/생존편향/과최적화 점검
- 파라미터 주변값을 조금 바꾸어도 결과가 급격히 붕괴하지 않는지 확인

### 12.4 위험 시나리오 테스트

- 2배 spread 확대
- 2배 slippage 및 체결 지연
- 경제지표 발표 직후 gap/spike
- 연속 손실 5/10회
- 20%/30% equity DD 도달
- margin level 하락
- 거래 중 브로커 연결 단절
- 가격 데이터 정지 또는 out-of-order ticks
- buy/sell 양방향 포지션이 동시에 쌓이는 상황

---

## 13. 성과 판정 기준

성공 여부를 누적 수익률 하나로 판단하지 않는다. 다음 항목을 함께 검토한다.

### 필수 공개 지표

- Net return (입출금 조정 여부 명시)
- CAGR 또는 기간 수익률(기간 명시)
- Equity MDD
- Balance MDD
- Profit Factor
- Sharpe 및 Sortino (수익률 빈도/무위험 수익률 가정 명시)
- 거래 수, 승률, 평균 이익/손실, 기대값
- 평균/최대 보유시간
- 연속 손실 최대값
- gross/net exposure
- 평균/최대 margin level
- commission / spread / swap / slippage 비용 분해
- 월별 및 레짐별 성과
- OOS와 워크포워드 성과

### 잠정 수용 조건

아래는 연구 통과를 위한 출발 기준이며, 수익 보장이나 실계좌 투입 허가가 아니다.

- OOS에서 거래 비용 차감 후 기대값이 양수
- OOS Profit Factor가 1.2 이상이고 극소수 거래에 수익이 집중되지 않음
- OOS Equity MDD가 10% 이하인 구간을 우선 탐색
- 비용 2배 스트레스에서 계좌 붕괴 또는 무제한 노출이 발생하지 않음
- 결과가 특정 한 달/한 방향/한 브로커에만 의존하지 않음
- paper trading에서 백테스트와 실시간 신호·체결 차이가 설명 가능

기준을 통과하지 못하면 기준을 낮춰 “성공”으로 만들지 말고, 실패 요인을 분석해 전략을 수정하거나 기각한다.

---

## 14. 에이전트 실행 순서 및 커뮤니케이션 규칙

에이전트는 다음 순서로 작업한다.

1. 저장소와 파일을 읽고 현재 상태를 요약한다. 기존 파일을 삭제하지 않는다.
2. Evidence Ledger를 작성한다. 모호한 숫자와 미확정 플랫폼을 목록화한다.
3. 회계 수치의 모순을 점검하고 재현 가능한 계산 스크립트를 만든다.
4. 전략 가설 명세서를 작성하고 각 가설을 별도 브랜치/모듈로 구현한다.
5. 데이터 파이프라인과 비용 모델부터 검증한다.
6. Python baseline 및 단위 테스트를 만든 뒤 후보 전략을 추가한다.
7. Python 결과가 안정된 후 Pine/MQL5 포팅을 수행한다.
8. 백테스트·OOS·스트레스 테스트를 실행하고 결과를 보고한다.
9. Paper/Demo 단계는 실주문 없는 안전 설정을 확인한 후 진행한다.
10. 최종 리포트에 검증된 것, 미검증인 것, 실패한 것, 다음에 필요한 자료를 분리해 기록한다.

### 작업 보고 형식

각 단계가 끝날 때마다 다음을 보고한다.

- 완료한 작업
- 변경/생성한 파일
- 실행한 명령과 테스트
- 통과/실패 결과
- 새롭게 확인된 사실
- 아직 모르는 것
- 다음 단계

필요한 데이터가 없으면 합리적인 안전 기본값으로 진행할 수 있는 부분을 먼저 완료하되, 그 값을 실제 OFSV3의 설정이라고 표현하지 않는다. 사용자의 계좌 자격증명, API 키, 실계좌 접근은 요구하지 않는다.

---

## 15. 조사 참고자료(공식 문서 우선)

다음 문서는 구현 및 검증 시 최신 내용을 다시 확인한다.

1. MetaTrader 5 Mobile Trading 도움말 — 모바일 앱의 차트·주문·거래내역 기능 설명  
   https://www.metatrader5.com/en/terminal/help/mobile_trading
2. MetaTrader 5 iPhone History — Orders/Deals/Positions, 체결 수량·가격·손익·Swap·Commission·Fee 설명  
   https://www.metatrader5.com/en/mobile-trading/iphone/help/history
3. MetaTrader 5 Trading Report — 계좌 결과·입출금·잔액·성장 그래프 등 리포트 설명  
   https://www.metatrader5.com/en/mobile-trading/iphone/help/trade/report
4. MQL5 AccountInfoDouble — Balance, Equity, Margin, Free Margin, Margin Level 조회  
   https://www.mql5.com/en/docs/account/accountinfodouble
5. MQL5 PositionSelect — netting과 hedging 계좌의 포지션 구조 차이  
   https://www.mql5.com/en/docs/trading/positionselect
6. MQL5 OnTick — EA의 새 호가 이벤트 처리  
   https://www.mql5.com/en/docs/event_handlers/ontick
7. MQL5 CTrade — 표준 거래 실행 클래스  
   https://www.mql5.com/en/docs/standardlibrary/tradeclasses/ctrade
8. MQL5 Testing Trading Strategies — Strategy Tester, tick generation, spread, real ticks 설명  
   https://www.mql5.com/en/docs/runtime/testing
9. TradingView Pine Script Alerts — `alert()` 및 전략 주문 체결 Alert 설명  
   https://www.tradingview.com/pine-script-docs/concepts/alerts/
10. TradingView Pine Script Strategies — 전략 주문/체결 시뮬레이션과 실행 설정  
    https://www.tradingview.com/pine-script-docs/concepts/strategies/
11. TradingView Repainting — 실시간 봉과 과거 봉 계산 차이, `barstate.isconfirmed` 관련 설명  
    https://www.tradingview.com/pine-script-docs/concepts/repainting/
12. TradingView Webhook Alerts — HTTP POST, 보안 및 민감정보 전송 금지 관련 설명  
    https://www.tradingview.com/support/solutions/43000529348-how-to-configure-webhooks/

공식 문서가 플랫폼 기능을 설명한다고 해서 해당 계정이 실제로 그 기능을 썼다는 증거가 되는 것은 아니다.

---

## 16. 최종 결과물 체크리스트

- [ ] `plan.md`를 실제 저장소 루트에 반영
- [ ] Evidence Ledger 및 원본 첨부 인벤토리
- [ ] 플랫폼 판별 리포트(MT4/MT5/TradingView 연결 여부 포함)
- [ ] Pine Script 코드 판독 노트
- [ ] 계좌 성과 수치 회계 감사
- [ ] 전략 가설 및 가정 등록부
- [ ] 데이터 품질 리포트
- [ ] Python 백테스트/성과 분석 엔진
- [ ] Pine Script 시각화/신호 프로토타입
- [ ] MQL5 EA(기본 DRY_RUN, live trading OFF)
- [ ] 단위/통합/위험 테스트 통과 로그
- [ ] OOS/워크포워드/비용 스트레스 리포트
- [ ] 데모/페이퍼 운용 리포트
- [ ] 최종 연구 보고서와 미해결 항목
- [ ] 실주문 비활성화 상태 확인

**최종 성공 기준은 화면과 비슷한 차트를 만드는 것이 아니다. 공개된 단서에서 어디까지 알 수 있는지를 정확히 한정하고, 독립적인 전략 가설을 현실적인 비용과 위험 아래 검증해, 재현 가능한 결론을 내는 것이다.**
