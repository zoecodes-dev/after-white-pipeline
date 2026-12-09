# 요구사항과 작업 단위 대응

사용자 스토리 단계는 없어 `requirements`의 FR을 기준으로 한다. 컴포넌트 대응은 `components`, 결정은 `decisions`에 있다.

| ID | Unit | Directory |
|---|---|---|
| FR1.1 | U1 | u1-canon-search |
| FR1.2 | U1 | u1-canon-search |
| FR1.3 | U1 | u1-canon-search |
| FR2.1 | U1 | u1-canon-search |
| FR2.2 | U1 | u1-canon-search |
| FR2.3 | U1 | u1-canon-search |
| FR2.4 | U1 | u1-canon-search |
| FR2.5 | U1 | u1-canon-search |
| FR3.1 | U2 | u2-memory |
| FR3.2 | U2 | u2-memory |
| FR3.3 | U2 | u2-memory |
| FR4.1 | U4 | u4-broadcast |
| FR4.2 | U4 | u4-broadcast |
| FR4.3 | U4 | u4-broadcast |
| FR4.4 | U4 | u4-broadcast |
| FR4.5 | U4 | u4-broadcast |
| FR4.6 | U4 | u4-broadcast |
| FR4.7 | U4 | u4-broadcast |
| FR5.1 | U3 | u3-model-eval |
| FR5.2 | U3 | u3-model-eval |
| FR5.3 | U3 | u3-model-eval |
| FR5.4 | U6 | u6-report |
| FR5.5 | U3 | u3-model-eval |
| FR6.1 | U5 | u5-production |
| FR6.2 | U5 | u5-production |
| FR7.1 | U6 | u6-report |
| FR7.2 | U6 | u6-report |
| FR7.3 | U6 | u6-report |

## 여러 단위에 걸치는 것

| 항목 | 단위 | 내용 |
|---|---|---|
| NFR1 누설 0 | U1, U2, U3, U4, U5 | U1 공개 시점 0~8, U2 요약·claim, U3 판정·정본 위반, U4 선택·생성, U5 콘티의 프롬프트 기록 시험 |
| NFR2 지연 | U1, U4 | 검색 p95, 첫 메시지 p50/p95 |
| NFR3 비용 | U2, U3, U4 | U2 사용량 보고, U3·U4 기록 |
| NFR4 시험 | 전부 (CI 기반은 U1) | 시험 먼저, API 없이 통과, CI에 pgvector |
| NFR5 백엔드와 비밀 | U4 | 배포 설정에서 CLI 백엔드 제외 |
| NFR6 관측 | U4 | `broadcast_runs` |
| NFR7 재현성 | U3 | 모델, 임베딩, 검색 방식, 커밋 저장 |

## 단위 안의 순서

| Unit | 순서 |
|---|---|
| U1 | FR1.1 → FR1.2, FR1.3 → FR2.1, FR2.2 → FR2.3, FR2.4 (FR2.5는 사람 작성 규칙) |
| U2 | FR3.1 → FR3.2 → FR3.3 |
| U3 | FR5.5 → FR5.1 → FR5.3 → FR5.2 |
| U4 | FR4.1, FR4.6 → FR4.2~FR4.5 → FR4.7 |
| U5 | FR6.2 → FR6.1 |
| U6 | FR5.4 → FR7.1~FR7.3 |
