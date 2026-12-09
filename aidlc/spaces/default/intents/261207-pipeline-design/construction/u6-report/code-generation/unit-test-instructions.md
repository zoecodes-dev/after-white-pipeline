# u6-report 시험 실행 안내

## 준비

`pytest`와 `pyproject.toml` 설정, 설치된 extra를 그대로 쓴다. DB 시험은 `pgvector`가 있는 PostgreSQL을 `127.0.0.1:5433`에 띄운다.

## 이 단위의 시험 실행

새 시험 파일이 생기기 전(Step 1):

```bash
.venv/bin/python -m pytest -q tests/test_evaluation.py tests/test_server.py
```

이후, DB 포함:

```bash
DATABASE_URL=postgresql://postgres@127.0.0.1:5433/postgres .venv/bin/python -m pytest -q tests/test_report.py tests/test_evaluation.py tests/test_server.py
```

## 시험 범위

| 파일 | 대상 | 개수(약) |
|---|---|---|
| `tests/test_report.py` | 집계, 표기 규칙, DB 읽기 | 7 (DB 1) |
| `tests/test_evaluation.py` | 게이트 연결 (추가만) | 2 |

커버리지 하한은 없다. 기존 시험은 모두 통과해야 한다.

## 가짜와 시험 자료

- 생성·판정 모델: `FakeBackend`. 실제 API는 부르지 않는다.
- DB: `tests/conftest.py`의 `db_url`.
- 정본: `seed/`를 읽기만 한다. 숨은 문장은 시험 코드에 베껴 적지 않는다.
