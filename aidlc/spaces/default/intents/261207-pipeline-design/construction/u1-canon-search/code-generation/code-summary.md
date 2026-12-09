# 코드 요약: u1-canon-search (bolt 2)

## 결과

정본 적재, 임베딩, 검색 틀, 카드의 사실 공급원 교체, CI 설정을 만들었다. 검색 SQL·병렬 검색·RRF 본문은 사람이 쓸 때까지 비어 있어 이 단위는 아직 완료가 아니다.

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 코드 | `src/afterwhite/embeddings.py`, `src/afterwhite/ingest.py`, `src/afterwhite/retrieval.py`, `scripts/measure_retrieval.py` |
| 새 시험·설정 | `tests/conftest.py`, `tests/test_embeddings.py`, `tests/test_ingest.py`, `tests/test_retrieval.py`, `.github/workflows/test.yml` |
| 수정 | `schema.sql`, `pyproject.toml`, `src/afterwhite/canon.py`, `src/afterwhite/persona.py`, `src/afterwhite/broadcast.py`, `tests/test_persona.py`, `tests/test_broadcast.py`(추가만), `EXPERIMENTS.md`(#7) |

삭제한 파일은 없고 `seed/`는 건드리지 않았다.

## 주요 결정

- `vector_search`, `keyword_search`, `rrf`, `hybrid_search`는 서명, 설명, `NotImplementedError`만 둔다.
- 적재는 DB에 쓰기 전에 seed를 검증하고, 트랜잭션 전에 임베딩한다.
- 임베딩 대상은 팬에게 보일 수 있는 사실만이다. 공개 시점 변경은 다른 모델의 청크에도 반영한다.
- 계약에 없는 보조 함수 두 개를 추가했다: `canon.speakable_facts`(카드, `AllFacts`, `HybridSearch` 공용), `Canon.from_dict`.
- `make_source(name, canon, spec, *, pool=None, embedder=None)`.
- `react`의 `first_message_ms`, `total_ms`에 검색 시간이 포함된다.

## 시험 결과

실패를 먼저 확인한 뒤 구현했다.

| 층 | 실패 확인 | 통과 |
|---|---|---|
| 데이터 모델 | 1 failed | 1 passed, 3 skipped |
| 적재 | ImportError | 12 passed, 10 skipped |
| 검색 | ImportError | 214 passed, 24 skipped |
| 카드·`react` | 51 failed | 전부 통과 |

최종 실행(2026-12-08, 로컬 PostgreSQL 17 + pgvector 0.8.7, `DATABASE_URL` 설정):

- 단위 시험 명령: 211 passed, 14 skipped
- 전체 `pytest -q`: 224 passed, 14 skipped
- DB 시험 10개 포함. 시작 전 기존 시험은 96개였다.

## 실행하지 않은 시험

| 대상 | 이유 |
|---|---|
| `handwritten` 표시 시험 14개 | 대상 함수를 사람이 아직 쓰지 않음 |
| CI 워크플로(`pgvector/pgvector:pg16`) | push하지 않음. PostgreSQL 16에서는 아직 확인하지 않음 |
| `scripts/measure_retrieval.py` | 검색 함수가 필요함 |
| 실제 `bge-m3`, OpenAI 임베딩 | `local` extra 미설치, API 키 미사용. `FakeEmbedder`로만 확인 |

## 계획과 다른 점

- Docker 데몬이 켜지지 않아 DB 시험은 임시 PostgreSQL 17 인스턴스(포트 5433)로 돌렸다. 이를 위해 이 컴퓨터의 PostgreSQL 17에 pgvector 0.8.7을 빌드해 넣었다.
- 이 컴퓨터의 `.venv`에는 `pip`이 없어 `uv pip install --python .venv/bin/python -e '.[dev,db,llm]'`로 설치했다. `unit-test-instructions.md`의 `.venv/bin/pip` 명령은 여기서 동작하지 않는다.
- `RecordingBackend`를 새로 만들지 않고 기존 `FakeBackend`를 썼다.

## 남은 한계

- `persona_specs`는 적재하지 않는다.
- seed에서 지운 stages, episodes, entities는 DB에서 지우지 않는다.
- 마이그레이션이 없다. 기존 DB는 새로 만들어야 한다.
- `RETRIEVAL` 설정을 읽는 호출부가 아직 없다.
- 적재의 `EMBEDDER` 기본값은 `bge-m3`다.

## 검색 함수를 쓸 때

- `excluded`는 `list(excluded)`로 넘긴다.
- 벡터는 `str(qvec)`로 넘기고 `%s::vector`로 받는다. `register_vector`는 필요 없다.
- 다 쓴 뒤 `tests/test_retrieval.py`의 `handwritten` 표시를 지우면 리뷰한다.
