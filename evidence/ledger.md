# Evidence Ledger — Phase 0 skeleton (스크리마만)

**상태: BLOCKED / UNKNOWN.** 캡처 원본 이미지가 이 머신에 없다(2026-11-27 재확인).
설계 문서 원칙에 따라 이미지 재공유(`Downloads/ofsv3-evidence/`, 최소 4장) 전까지는
파일 포맷·스크리마만 선작성하고, 모든 항목을 UNKNOWN으로 남긴다.

- 잠정 관찰 초안(E-001~E-017)은 `plan.md` §2.2에 존재하나, **원본 이미지 재판독으로
  검증되지 않았으므로** 이 ledger에 전사하지 않는다. 재공유 시 원본 판독 결과로만 채운다.
- `ledger.csv` / `manifest.csv` 스크리마와 동일 필드를 사용한다.

## 필드 정의

| 필드 | 정의 |
|---|---|
| file_id | `F-###` — 원본 파일 고유 ID (manifest.csv 연결 키) |
| evidence_id | `E-###` — 관찰 문구 고유 ID |
| content | 화면에서 관찰된 내용 원문 그대로 |
| status | OBSERVED / CLAIMED / INFERRED / UNKNOWN / TESTED |
| confidence | 높음 / 중간 / 낮음 |
| source_file_id | 근거 파일 (manifest.csv의 file_id) |
| screen_location | 화면 내 위치 (예: 상단 오버레이, 거래내역 3행) |
| read_method | manual / OCR |
| verified_against_original | true/false — 원본 이미지 해상도로 재확인 여부 |
| notes | 모호성·환산·판독 불가 항목 |

## 완료 기준 (plan §9 Phase 0)

- 모든 관찰 문구에 파일/화면 출처가 연결됨
- 판독 불가 숫자를 추정으로 확정하지 않음 → `ambiguous_values.md`로 이동
