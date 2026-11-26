# Ambiguous Values — 판독 확정 전 보류 항목

원본 이미지 재공유 전까지 전부 **UNKNOWN**. 추정으로 확정하지 않는다 (plan §0 원칙 9).

| ID | 항목 | 현재 상태 | 해소 조건 |
|---|---|---|---|
| A-01 | `¥` 표시 계좌의 통화 — JPY 계좌인가 KRW 환산인가 | UNKNOWN (설계 OQ4) | 게시물 원문/계좌 명세 판독. XIRR 계산에 영향 |
| A-02 | 세션 창 `09:00~23:00`/`09:00~25:00`의 기준 타임존 | UNKNOWN (설계 OQ5) | 게시물 원문 판독 |
| A-03 | Pine 화면 코드가 visualization인지 strategy인지 | UNKNOWN (plan E-010) | 원본 OCR/수동 판독. 실패 시 두 변형 가설로 분리 (설계 OQ6) |
| A-04 | Max DD 16/27/18/9/29%의 산식·기간·Balance/Equity 기준 | UNKNOWN (plan E-008) | 원본 문구 판독 + 계좌 리포트 대조 |
| A-05 | `¥8,838,947 ($55,762)`가 Balance/Equity/profit/payout 중 무엇인지 | UNKNOWN (plan E-017) | 원본 문구 판독 |
| A-06 | lot 값 전체 목록 (`0.01~0.5` 일부만 판독됨) | UNKNOWN (plan E-004) | 원본 해상도로 재판독 |
| A-07 | `AutoLot 0.01~10` 범위 주장의 실제 근거 화면 | UNKNOWN (plan E-005) | 원본 판독. 우리 구현의 기본 범위가 아님 |
