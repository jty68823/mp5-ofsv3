# OFSV3 프레임 갤러리 분석 요청서 for Codex

> **작성일**: 2025-11-29  
> **대상**: Codex (또는 동등한 비전+코드 분석 에이전트)  
> **목표**: 플래그된 **306개** 프레임 → **구조화 데이터셋** → **OFSV3 매매 알고리즘(룰셋) 완전 추출**

---

## 1. 배경 & 목표

### 1.1 프로젝트 개요
- **OFSV3**: 볼륨 프로파일 + 감정 지수 + 4필터 시스템 기반 자동매매 전략
- **데이터**: 12개 릴(Reel) × 734프레임 → **중요 장면 306개 플래깅 완료**
- **현재 상태**: `flagged_frames.json`에 `reel, frame, index, timestamp` 저장됨

### 1.2 최종 산출물 (Deliverables)

| # | 산출물 | 형식 | 용도 |
|---|--------|------|------|
| 1 | **프레임별 상세 분석표** | `frame_analysis.json` | 원시 데이터 검증용 |
| 2 | **셋업 패턴 카탈로그** | `setup_patterns.md` | 반복 패턴 문서화 |
| 3 | **진입/청산 룰셋** | `trading_rules.yaml` | 실전 봇 이식용 |
| 4 | **백테스트용 시그널 시계열** | `signals.parquet` | 벡터화 백테스트 |
| 5 | **알고리즘 명세서** | `algorithm_spec.md` | **최종 목표: 매매 알고리즘 완전 재현** |

---

## 2. 입력 데이터 (Input)

### 2.1 flagged_frames.json 구조
```json
[
  {
    "reel": "reel_2_ofsv3_allin_large_1",
    "frame": "reel_2_ofsv3_allin_large_1_frame_10_0s.jpg",
    "index": 2,
    "timestamp": "10.0"
  },
  ...
]
```
- **총 197개 엔트리**, 12개 릴에 분포
- `frame` 필드에서 타임스탬프 파싱 가능: `frame_10_5s.jpg` → `10.5초`

### 2.2 릴(Reel)별 전략 메타데이터
| Reel ID | 전략 유형 | 설명 | 프레임 수 |
|---------|-----------|------|-----------|
| `reel_1_volume_basics` | 교육용 | 볼륨 프로파일 기초 | 54 |
| `reel_2_ofsv3_allin_large_1` | **실전: All-In Large ①** | 대형 올인 첫 번째 | 22 |
| `reel_3_allin_basics` | 교육용 | 난진(Nanzin) 기초 | 53 |
| `reel_4_emotional_index` | 심리 | 감정 지수 해설 | 54 |
| `reel_5_aurum_note_crash` | 분석 | AURUM 노트: 크래시 장 | 48 |
| `reel_6_ofsv3_allin_large_2` | **실전: All-In Large ②** | 대형 올인 두 번째 | 20 |
| `reel_7_ofsv3_safe_type` | **실전: Safe Type** | 안전형 운용 | 17 |
| `reel_8_after_downtime` | **실전: 2주 휴식 후** | 다운타임 후 재개 | 19 |
| `reel_9_detailed_analysis` | **실전: Large Detailed ③** | 상세 분석 (4필터) | 20 |
| `reel_10_hands_off` | **실전: Hands-Off** | 핸즈오프 자동매매 | 18 |
| `reel_11_advanced_4filters` | **실전: Advanced 4Filters** | 4필터 고도화 | 22 |
| `reel_12_vah_area` | **실전: VaH Area** | VAH 구간 집중 | 17 |

> **핵심 실전 릴**: 2, 5, 6, 7, 8, 9, 10, 11, 12 (9개, **306개** 플래그 집중)

---

## 3. 분석 태스크 (Tasks for Codex)

### Task 1: 프레임별 비전 분석 (Vision Analysis)
각 플래그 프레임 이미지에서 다음 정보 추출:

```yaml
# 출력 스키마: frame_analysis.json
- reel: string
  frame: string
  timestamp: float
  signals:                    # 화살표/마커 감지 결과
    - type: enum[SHORT_ENTRY, LONG_ENTRY, PARTIAL_TP, FULL_EXIT, NANZIN_ADD, VAH_VAL, FILTER_BLOCK]
      color: enum[red, green, blue, gray, yellow, purple]
      count: int
      position: enum[VAH, VAL, POC, candle_body, candle_wick, below_candle, above_candle, oscillator]
      price_level: float?     # 가능하면 가격 레벨 추정
  chart_context:
    volume_profile:
      current_price_vs: enum[above_VAH, VAH_touch, between_VAH_POC, POC_touch, between_POC_VAL, VAL_touch, below_VAL]
      poc_price: float?
      vah_price: float?
      val_price: float?
    emotional_index:
      value: float?           # 0-100 스케일 추정
      regime: enum[extreme_fear, fear, neutral, greed, extreme_greed]
    filters_active:           # 4필터 온/오프 상태
      volume_filter: bool
      trend_filter: bool
      vp_filter: bool
      emotion_filter: bool
    candle_pattern: enum[bullish_engulfing, bearish_engulfing, hammer, shooting_star, doji, strong_bull, strong_bear, inside_bar, outside_bar, none]
    timeframe: enum[1m, 3m, 5m, 15m, 1h, 4h]  # 차트 하단 표시에서 추출
  setup_pattern: string       # 패턴명 (자동 부여 또는 추후 클러스터링용)
  holding_time_sec: int?      # 다음 청산 신호까지 시간 (시퀀스 분석으로 산출)
  outcome: enum[TP1, TP2, TP3, SL, BE, UNKNOWN]  # 결과 추정
```

### Task 2: 시퀀스 분석 → 홀딩 타임/결과 산출
- 동일 `reel` 내 `timestamp` 순 정렬
- **진입 신호(SHORT/LONG/NANZIN) → 청산 신호(PARTIAL_TP/FULL_EXIT) 매칭**
- 홀딩 타임 = `exit_timestamp - entry_timestamp`
- 결과 판정: 부분 익절 수, 최종 청산가 대비 진입가 비교

### Task 3: 패턴 클러스터링 (Pattern Clustering)
- `signals + chart_context` 피처 벡터화
- 유사도 기반 그룹화 (예: K-means, HDBSCAN)
- 각 클러스터에 **패턴명** 부여:
  - `VAH_rejection_short_allin`
  - `POC_bounce_long_safe`
  - `emotion_filter_block_no_entry`
  - `nanzin_pyramid_add`
  - `hands_off_auto_tp`
  - ...

### Task 4: 셋업 패턴 카탈로그 작성 (setup_patterns.md)
```markdown
## Pattern: VAH_rejection_short_allin
- **빈도**: 23회 (전체 197 중 11.7%)
- **승률**: 78% (TP 도달 / 전체)
- **평균 홀딩**: 42초
- **평균 R:R**: 1:2.3
- **필수 조건**:
  - 가격 ≥ VAH 터치
  - 빨간 화살표(SHORT) 출현
  - 4필터 모두 ON
  - 감정 지수 > 70 (극탐욕)
- **진입**: VAH 터치 캔들 종가 시장가 숏
- **청산**: 1차 TP at POC (50%), 2차 TP at VAL (30%), SL at VAH+0.5% (20%)
- **대표 프레임**: reel_2_frame_10_0s, reel_6_frame_11_5s, reel_12_frame_0_0s
```

### Task 5: 매매 알고리즘 완전 추출 (algorithm_spec.md) ← **최종 목표**
```markdown
# OFSV3 Trading Algorithm Specification v1.0

## 1. 시장 레짐 필터 (Market Regime Filter)
```python
def check_regime(emotional_index, volume_profile):
    if emotional_index > 80: return "EXTREME_GREED"   # 숏 바이어스
    if emotional_index < 20: return "EXTREME_FEAR"    # 롱 바이어스
    if vp_price > VAH: return "ABOVE_VAH"
    if vp_price < VAL: return "BELOW_VAL"
    return "NEUTRAL"
```

## 2. 4필터 시스템 (4-Filter System)
```python
FILTERS = {
    "volume_filter": lambda: current_volume > avg_volume * 1.5,
    "trend_filter": lambda: adx > 25 and di_plus > di_minus,  # 롱일 때
    "vp_filter": lambda: price_touching(VAH) or price_touching(VAL) or price_touching(POC),
    "emotion_filter": lambda: emotional_index in EXTREME_ZONES
}

def all_filters_pass():
    return all(f() for f in FILTERS.values())
```

## 3. 진입 로직 (Entry Logic)
### 3.1 All-In Large (릴 2, 6, 9)
```python
def enter_allin_large(side, price):
    if not all_filters_pass(): return None
    if side == "SHORT" and price >= VAH:
        return Order(side="SELL", type="MARKET", size=FULL_POSITION, tag="ALLIN_LARGE_SHORT")
    if side == "LONG" and price <= VAL:
        return Order(side="BUY", type="MARKET", size=FULL_POSITION, tag="ALLIN_LARGE_LONG")
```

### 3.2 Safe Type (릴 7)
```python
def enter_safe_type(side, price):
    if not (filters.volume and filters.vp): return None
    # 1/3 포지션만 진입
    return Order(side=side, size=POSITION_SIZE * 0.33, tag="SAFE_TYPE")
```

### 3.3 Hands-Off (릴 10)
```python
def enter_hands_off():
    # 완전 자동: 필터 통과 시 자동 진입/청산
    if signal := auto_signal_generator():
        return execute_signal(signal)
```

### 3.4 Nanzin Pyramid (릴 3, 11)
```python
def nanzin_add(position, price, level):
    # 피라미딩: 1차 진입 후 손실 시 물타기
    if level <= 3 and price_improved(position, level):
        return Order(side=position.side, size=BASE_SIZE * (1.5 ** level), tag=f"NANZIN_L{level}")
```

## 4. 청산 로직 (Exit Logic)
```python
EXIT_RULES = {
    "PARTIAL_TP_1": {"trigger": "price == POC", "size_pct": 50},
    "PARTIAL_TP_2": {"trigger": "price == VAL/VAH", "size_pct": 30},
    "FULL_EXIT":    {"trigger": "opposite_signal or SL_hit", "size_pct": 20},
    "STOP_LOSS":    {"trigger": "price > VAH+0.5% (short) or < VAL-0.5% (long)", "size_pct": 100}
}
```

## 5. 리스크 관리 (Risk Management)
- **최대 포지션**: 계좌 10% (All-In), 3% (Safe), 5% (Hands-Off)
- **일일 손실 한도**: -3% 계좌
- **최대 동시 포지션**: 3개 (다른 심볼)
- **상관관계 필터**: BTC/ETH 동방향 포지션 금지

## 6. 파라미터 테이블 (Parameters)
| 파라미터 | 기본값 | 최적화 범위 | 비고 |
|----------|--------|-------------|------|
| VAH/VAL 터치 허용 범위 | 0.1% | 0.05~0.3% | 틱 단위 조정 |
| 감정 지수 극단 임계값 | 80/20 | 70~90 / 10~30 | 레짐별 상이 |
| 필터 최소 통과 수 | 4/4 | 3/4 ~ 4/4 | Safe Type은 2/4 |
| 피라미딩 최대 레벨 | 3 | 2~4 | Nanzin 전용 |
| 부분 익절 비율 | 50/30/20 | 가변 | 백테스트로 최적화 |

---

## 4. Codex에게 주는 프롬프트 (Copy-Paste Ready)

```
역할: 퀀트 리서처 + 컴퓨터 비전 엔지니어 + 알고리즘 트레이더

입력 자료:
1. flagged_frames.json (197개 프레임 메타데이터)
2. 12개 릴의 프레임 이미지들 (로컬 경로 또는 업로드)
3. 위 문서의 릴별 전략 메타데이터

작업 순서:
1. [Vision] 각 프레임에서 화살표/마커/차트 요소 감지 → frame_analysis.json 생성
2. [Sequence] 타임스탬프 순 시퀀스 분석 → 진입→청산 매칭, 홀딩타임, 결과 산출
3. [Clustering] 시그널+컨텍스트 피처로 패턴 클러스터링 → 패턴명 부여
4. [Catalog] setup_patterns.md 작성 (패턴별 통계, 조건, 대표 프레임)
5. [Algorithm] algorithm_spec.md 작성 ← **최종 산출물**
   - 파이썬 의사코드 수준의 완전한 진입/청산/리스크 로직
   - 파라미터 테이블 (기본값 + 최적화 범위)
   - 실전 봇 이식 즉시 가능한 구체성

제약:
- 추측 금지: 이미지에서 읽히는 것만 기술, 불확실하면 `confidence: low` 표시
- 하드코딩된 매직넘버 금지: 모두 파라미터화
- 한국어 주석 필수, 변수/함수명은 영문

출력 파일:
- frame_analysis.json
- setup_patterns.md
- algorithm_spec.md
- trading_rules.yaml (파라미터만 별도 추출)
- signals.parquet (백테스트용 시계열: timestamp, reel, signal_type, price_level, filters_state)
```

---

## 5. 실행 체크리스트

- [ ] Codex에 이미지 업로드 또는 로컬 경로 전달
- [ ] 위 프롬프트 복사해 실행
- [ ] 1차 출력(`frame_analysis.json`) 검증: 임의 10개 프레임 수동 대조
- [ ] 패턴 카탈로그(`setup_patterns.md`) 리뷰: 승률/빈도 합리성 확인
- [ ] 알고리즘 명세(`algorithm_spec.md`) 리뷰: 로직 구멍 없는지, 파라미터화 완전한지
- [ ] `trading_rules.yaml` → 백테스트 엔진 이식 테스트
- [ ] 워크포워드 검증: OOS 기간에서 시그널 발생률/승률 확인

---

## 6. 참고: 현재 플래그 분포 (추가 분석용)

```python
# 릴별 플래그 수 (flagged_frames.json 기준, 총 306개)
REEL_FLAG_COUNTS = {
    "reel_2_ofsv3_allin_large_1": 38,
    "reel_5_aurum_note_crash": 55,
    "reel_6_ofsv3_allin_large_2": 33,
    "reel_7_ofsv3_safe_type": 26,
    "reel_8_after_downtime": 32,
    "reel_9_detailed_analysis": 33,
    "reel_10_hands_off": 32,
    "reel_11_advanced_4filters": 34,
    "reel_12_vah_area": 23,
    # 교육용 릴(1,3,4)은 플래그 0
}
```

> **핵심 인사이트**: `reel_5_aurum_note_crash`(크래시 장 분석)가 최다 플래그(55개) → **하락장/크래시 대응 패턴**이 풍부함. `reel_2,6,11`(All-In/Advanced)도 고르게 분포 → **핵심 실전 패턴** 잘 커버됨. 총 306개 플래그(기존 197개 대비 +109개)로 분석 데이터 대폭 증가.

---

## 7. 다음 단계 (Post-Codex)

1. **백테스트 엔진 연동**: `signals.parquet` → 벡터화 백테스트 (VectorBT / Backtrader)
2. **파라미터 최적화**: Optuna로 워크포워드 최적화
3. **페이퍼 트레이딩**: 시뮬레이션 2주 운영
4. **실전 이식**: 실제 거래소 API 연동 (바이비트/바이낸스)

---

*이 문서는 `C:\Users\USER\ofsv3-research\codex_analysis_request.md`에 저장됨. Codex 세션 시작 시 이 파일 전체를 컨텍스트로 전달하세요.*