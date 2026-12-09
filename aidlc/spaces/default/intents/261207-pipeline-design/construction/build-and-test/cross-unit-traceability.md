# 단위 사이 추적 결과

`aidlc engine sensor-traceability --stage build-and-test` 출력(2026-12-09) 기준.

**판정: 실패** (미충족 3개: FR2.1, FR2.3, NFR2)

## 요구사항별 충족

| ID | 충족 | 만든 단위와 파일 |
|---|---|---|
| FR1.1 | 예 | u1 `src/afterwhite/ingest.py` |
| FR1.2 | 예 | u1 `embeddings.py` |
| FR1.3 | 예 | u1 `schema.sql` |
| FR2.1 | **아니오** | 없음 |
| FR2.2 | 예 | u1 `retrieval.py` |
| FR2.3 | **아니오** | 없음 |
| FR2.4 | 예 | u1 `retrieval.py` |
| FR2.5 | 예 | u1 `retrieval.py` |
| FR3.1, FR3.2 | 예 | u2 `memory.py` |
| FR3.3 | 예 | u2 `world.py` |
| FR4.1, FR4.6 | 예 | u4 `replies.py` |
| FR4.2, FR4.3, FR4.5 | 예 | u4 `broadcast.py` |
| FR4.4 | 예 | u4 `guard.py` |
| FR4.7 | 예 | u4 `server.py` |
| FR5.1, FR5.2 | 예 | u3 `evaluation.py` |
| FR5.3 | 예 | u3 `scripts/run_eval.py` |
| FR5.4 | 예 | u6 `report.py` |
| FR5.5 | 예 | u3 `guard.py` |
| FR6.1 | 예 | u5 `production.py` |
| FR6.2 | 예 | u5 `tests/test_production.py` |
| FR7.1, FR7.2, FR7.3 | 예 | u6 `README.md` |
| NFR1 | 예 | u1~u6의 시험 파일 |
| NFR2 | **아니오** | 없음 |
| NFR3 | 예 | u3 `evaluation.py`, u4 `broadcast.py`, u6 `report.py` |
| NFR4 | 예 | u5, u6 시험 |
| NFR5 | 예 | u4 `server.py` |
| NFR6 | 예 | u4 `schema.sql` |
| NFR7 | 예 | u3 `evaluation.py`, u6 `report.py` |

## 미충족 항목

- **FR2.1, FR2.3**: `retrieval.py`의 `vector_search`, `keyword_search`, `rrf`, `hybrid_search`는 프로젝트 규칙상 사람이 먼저 손으로 쓰는 함수라 만들지 않았다. 단위 u1은 서명과 `handwritten` 시험까지 만들었다. 다른 단위가 넘겨받은 것이 아니고 아무도 만들지 않았다.
- **NFR2**: 지연 목표 자체의 측정은 실제 API 키가 필요하다. 측정 스크립트(`scripts/measure_broadcast.py`, u4)는 있다. 단위 u4의 추적 기록에도 Deferred로 적혀 있다.
