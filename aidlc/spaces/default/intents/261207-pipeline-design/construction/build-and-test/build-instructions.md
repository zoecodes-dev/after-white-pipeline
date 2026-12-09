# 빌드 안내

근거: 단위별 code-generation-plan(설치와 extra), code-summary(만든 파일과 한계), unit-test-instructions(단위 시험 명령).

## 준비

- Python 3.11 이상(확인한 환경: 3.12.16), `uv`, `.venv`.
- DB 시험용 PostgreSQL 16 이상과 `pgvector`, `pg_trgm`. 시험은 `127.0.0.1:5433`을 쓴다. Docker가 없으면 `pgvector`를 넣은 로컬 클러스터를 5433으로 띄운다.

```bash
uv pip install --python .venv/bin/python -e '.[dev,db,llm,server,production]'
```

로컬 임베딩(bge-m3)을 직접 쓸 때만 `local` extra를 더한다. 시험과 CI는 쓰지 않는다.

## 환경 변수

| 변수 | 용도 |
|---|---|
| `DATABASE_URL` | DB 시험, 방송 서버, 적재 |
| `EVAL_DATABASE_URL` | 평가 전용 DB(이름에 `eval` 단어) |
| `MEASURE_DATABASE_URL` | 방송 지연 측정 전용 DB |
| `PUBLISHED_SEQ`, `BACKEND`, `MODEL`, `SELECTOR_MODEL`, `CHECKER_MODEL`(선택), `EMBEDDER` | 방송 서버 설정 |
| `ALLOW_KEYWORD_GATE=1` | 혼자 시험할 때만. `leak_hits`가 비어 있어도 서버를 연다 |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` | API 백엔드(실제 호출, 비용 발생). 저장소와 로그에 남기지 않는다 |

## 빌드 명령

컴파일 단계가 없는 파이썬 패키지라 구문과 import를 확인한다.

```bash
.venv/bin/python -m compileall -q src scripts tests
.venv/bin/python -c "import afterwhite, afterwhite.server, afterwhite.production, afterwhite.report"
```

DB 스키마와 정본 적재(방송 DB):

```bash
psql "$DATABASE_URL" -f schema.sql
python -m afterwhite.ingest
```

## 확인

- 위 두 명령이 출력 없이 끝나고 오류가 없다.
- `.venv/bin/python -m pytest -q` (DB 없이) 가 통과한다.

## 자주 나는 문제

- `--factory` 없이 `uvicorn afterwhite.server:create_app`을 띄우면 실패한다. README의 명령을 그대로 쓴다.
- `guard.leak_hits가 비어 있어 시작할 수 없음`: 사람이 쓰는 함수가 아직 없다는 뜻이다. 혼자 시험할 때만 `ALLOW_KEYWORD_GATE=1`.
- DB 시험이 모두 건너뛰어짐: `DATABASE_URL`이 없다. CI에서는 건너뛰지 않고 실패한다.
- 평가가 "평가 전용이 아니라서 비우지 않음"으로 멈춤: DB나 스키마 이름에 `eval`이 없다.
