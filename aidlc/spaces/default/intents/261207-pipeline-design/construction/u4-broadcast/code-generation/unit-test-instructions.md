# u4-broadcast 시험 실행 안내

## 준비

`pytest`와 `pyproject.toml` 설정은 그대로 쓴다. Step 1에서 `server` extra를 설치한다.

```bash
uv pip install --python .venv/bin/python -e '.[dev,db,llm,server]'
```

DB 시험에는 `pgvector`와 `pg_trgm`이 있는 PostgreSQL이 필요하다. `127.0.0.1:5433`에 하나를 띄운다.

- Docker: `docker run -d --name afterwhite-test-db -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:5433:5432 pgvector/pgvector:pg16`
- Docker가 없으면: `pgvector`를 넣은 로컬 PostgreSQL의 임시 클러스터를 포트 5433으로 띄운다.

## 이 단위의 시험 실행

DB 없이:

```bash
.venv/bin/python -m pytest -q tests/test_replies.py tests/test_guard.py tests/test_broadcast.py tests/test_server.py tests/test_persona.py
```

DB 포함:

```bash
DATABASE_URL=postgresql://postgres@127.0.0.1:5433/postgres .venv/bin/python -m pytest -q tests/test_replies.py tests/test_guard.py tests/test_broadcast.py tests/test_server.py tests/test_persona.py
```

새 시험 파일이 생기기 전(Step 2)에는 있는 파일만으로 확인한다.

```bash
.venv/bin/python -m pytest -q tests/test_guard.py tests/test_broadcast.py tests/test_persona.py
```

## 시험 범위

| 파일 | 대상 | 개수(약) |
|---|---|---|
| `tests/test_replies.py` | 접수, 위기 신호, 선택 | 10 (DB 2) |
| `tests/test_guard.py` | 게이트, 검사 모델 (추가만) | 10 |
| `tests/test_broadcast.py` | 파이프라인 (추가만) | 10 (DB 2) |
| `tests/test_server.py` | HTTP, SSE, 시작 조건 | 6 (DB 4) |

커버리지 하한은 없다. 기존 시험은 모두 통과해야 한다.

## 가짜와 시험 자료

- 생성·선택·검사 모델: `FakeBackend`. 실제 API는 부르지 않는다.
- 임베딩: `FakeEmbedder`.
- HTTP: FastAPI의 `TestClient`.
- DB: `tests/conftest.py`의 `db_url`.
- 정본: `seed/`를 읽기만 한다. 숨은 문장은 시험 코드에 베껴 적지 않는다.
