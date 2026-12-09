# 통합 시험 안내

단위 사이 경계를 확인한다. 가짜 모델과 가짜 임베더만 쓰고, DB는 실제 PostgreSQL(pgvector)이다.

## 준비

`build-instructions.md`의 설치와 `127.0.0.1:5433` DB.

## 실행

```bash
DATABASE_URL=postgresql://postgres@127.0.0.1:5433/postgres .venv/bin/python -m pytest -q
```

DB 없이 돌리면 DB 시험이 건너뛰어진다(526 passed, 85 skipped).

## 경계별 시험

| 경계 | 시험 |
|---|---|
| 정본 적재 → 검색 → 카드 | `tests/test_ingest.py`, `tests/test_persona.py`, `tests/test_retrieval.py` |
| 반응 → 기억 저장 → 회상 → 세계 상태 | `tests/test_broadcast.py`, `tests/test_memory.py`, `tests/test_world_store.py` |
| 반응 → 게이트 → 평가 지표 → 결과 표 | `tests/test_guard.py`, `tests/test_evaluation.py`, `tests/test_report.py` |
| 답장 접수 → 선택 → 방송 → SSE | `tests/test_replies.py`, `tests/test_server.py` |
| 정본 → 콘티 초안 → 정본 위반 검사 | `tests/test_production.py` |
| 방송 경로와 제작 경로 분리 | `tests/test_production.py`(방송 모듈이 `production`을 import하지 않음) |

## 사람이 쓰는 함수

`@pytest.mark.handwritten`이 붙은 시험 25건(`leak_hits` 11, 검색 14)은 함수를 쓴 뒤 표시를 지우고 위 명령으로 돌린다.

## 이 단계에서 돌릴 수 없는 것

실제 API가 필요한 평가·지연 측정은 `README.md`의 명령으로 사람이 돌린다(비용 발생). 가짜 모델로는 `scripts/measure_broadcast.py --fake`가 스크립트 동작만 확인한다.
