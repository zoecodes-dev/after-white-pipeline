# u2-memory 시험 실행 안내

## 준비

`pytest`와 `pyproject.toml` 설정은 그대로 쓴다. 의존성은 U1에서 설치한 `.[dev,db,llm]`이면 된다.

DB 시험에는 `pgvector`와 `pg_trgm`이 있는 PostgreSQL이 필요하다. `127.0.0.1:5433`에 하나를 띄운다.

- Docker: `docker run -d --name afterwhite-test-db -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:5433:5432 pgvector/pgvector:pg16`
- Docker가 없으면: `pgvector`를 넣은 로컬 PostgreSQL의 임시 클러스터를 포트 5433으로 띄운다.

## 이 단위의 시험 실행

DB 없이:

```bash
.venv/bin/python -m pytest -q tests/test_guard.py tests/test_memory.py tests/test_world_store.py tests/test_usage.py tests/test_broadcast.py tests/test_persona.py tests/test_cli_runner.py
```

DB 포함:

```bash
DATABASE_URL=postgresql://postgres@127.0.0.1:5433/postgres .venv/bin/python -m pytest -q tests/test_guard.py tests/test_memory.py tests/test_world_store.py tests/test_usage.py tests/test_broadcast.py tests/test_persona.py tests/test_cli_runner.py
```

새 시험 파일이 생기기 전(Step 2)에는 있는 파일만으로 확인한다.

```bash
.venv/bin/python -m pytest -q tests/test_broadcast.py tests/test_persona.py tests/test_cli_runner.py
```

## 시험 범위

| 파일 | 대상 | 개수(약) |
|---|---|---|
| `tests/test_guard.py` | `hidden_hits`, `check_message`, `personal_info_hits` | 7 |
| `tests/test_memory.py` | 저장, 회상, 격리, 공개 시점, claim 추출 | 8 |
| `tests/test_world_store.py` | 초기화, 저장, 모순 기록 | 6 |
| `tests/test_usage.py` | 백엔드 사용량 보고 | 5 |
| `tests/test_broadcast.py` | `react`의 `recall`, `on_usage` (추가만) | 4 |

커버리지 하한은 없다. 기존 시험은 모두 통과해야 한다.

## 가짜와 시험 자료

- 모델: `FakeBackend`. `calls`로 프롬프트를 확인한다. 실제 API는 부르지 않는다.
- API 백엔드 사용량: 가짜 `client`를 주입한다.
- 임베딩: `FakeEmbedder`.
- DB: `tests/conftest.py`의 `db_url`(임시 스키마). `DATABASE_URL`이 없으면 건너뛰고 CI에서는 실패한다.
- 정본과 명세: `seed/`를 읽기만 한다. 숨은 문장은 시험 코드에 베껴 적지 않고 seed에서 골라 쓴다.
