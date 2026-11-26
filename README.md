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

## 현재 상태 (2026-11-27)

| 항목 | 상태 |
|---|---|
| Phase 0 Evidence Ledger | **BLOCKED** — 캡처 원본 이미지 미공유 (`Downloads/ofsv3-evidence/` 대기). 스크리마만 선작성 |
| Phase 1 플랫폼 판별 | **BLOCKED** — 이미지에 의존 |
| Phase 2 회계 감사 | 완료 — `src/analytics/performance.py` (19 테스트) + `research/performance_claim_audit.md` |
| Phase 3 가설 명세서 | 완료 — `research/strategy_hypotheses.md` + `research/assumption_register.csv` + config `hypotheses:` |
| Phase 4 데이터 (Dukascopy) | 다음 단계 — 이미지/MT5 없이 진행 가능 |
| Phase 6 Pine / Phase 7 MQL5 | **게이트 잠김** — TradingView 플랜 / MT5 터미널+데모 확정 전까지 검증 유보(UNVERIFIED) |
| MT5 환경 | 미설치 (2026-11-27 인벤토리 확인) |
| Python | 3.14.6 |

## 실행

```bash
# 테스트 (pytest 게이트: 통과 없이는 커밋 금지 관행)
python -m pytest

# 성과 주장 회계 감사 리포트 재생성 (plan §2.3 숫자를 fixture로 사용)
python scripts/run_claim_audit.py
```

## 구조 (설계 D1 "Smaller arrangement" 배치)

- `src/data/` — loader+normalizer+quality_checks 통합 1모듈 (Phase 4)
- `src/signals/`, `src/risk/`, `src/execution/`, `src/backtest/` — 각 1모듈 (Phase 5)
- `src/analytics/` — performance + metrics 1패키지 (Phase 2~)
- `config/research.yaml` — 전략·리스크·실행 설정 단일 YAML
- `mql5/Include/` — Engine.mqh + Logger.mqh 2개 (Phase 7, 게이트 후)
- `pine/` — Overlay + Strategy 2개 (Phase 6, 게이트 후)

## 통과 판정 (설계 Success Criteria ①~⑤ — 단일 하드 게이트)

① OOS 비용 차감 기대값 > 0 · ② PF ≥ 1.2(극소수 거래 집중 없음) · ③ 비용 2배 스트레스에서
계좌 붕괴·무제한 노출 없음 · ④ paper 단계 백테스트-실시간 차이 설명 가능 · ⑤ 전 단계 live
주문 비활성 확인 테스트 통과. (탐색 우선순위: Equity MDD ≤ 10% — 미달은 실패가 아닌 열화 신호)

**OFSV3 원본과의 parity는 완료 조건이 아니며, 실패로도 간주하지 않는다** — 화면 숫자의
내부 모순으로 parity는 원천 검증 불가능 (설계 EUREKA, `research/performance_claim_audit.md`).
