# 코드 생성 계획: u1-canon-search (bolt 2, 마감 12/15)

## Summary

- Builds: 정본 DB 적재, 임베딩, 검색 틀, 카드의 사실 공급원 교체, DB 시험 기반과 CI. 검색 SQL·병렬 검색·RRF 본문은 사람이 씁니다.
- Touches: `schema.sql`, `src/afterwhite/{canon,ingest,embeddings,retrieval,persona,broadcast}.py`, `tests/`, `pyproject.toml`, `.github/workflows/test.yml`, `scripts/measure_retrieval.py`, `EXPERIMENTS.md`
- Tests: 새 시험 약 35개 (단위 + 실제 PostgreSQL 통합), 사람 작성 함수 시험은 `handwritten` 표시로 건너뜀

## 사람이 쓰는 것 (AI는 본문을 쓰지 않음)

`src/afterwhite/retrieval.py`의 네 함수다. AI는 서명, `NotImplementedError` 본문, 시험, 호출부까지만 만든다.

| 함수 | 시험이 확인하는 것 |
|---|---|
| `vector_search` | 공개 시점 0~8, `superseded_by`, 제외 목록, `embed_model`이 같은 `WHERE`에서 걸러짐 |
| `keyword_search` | 위와 같음 |
| `rrf` | 순위 합산, 한쪽에만 있는 항목, 빈 입력 |
| `hybrid_search` | 연결 두 개로 병렬 실행, `k`개 반환 |

사람이 쓴 뒤 시험의 `handwritten` 표시를 지우면 AI가 리뷰한다. 표시가 0건이 되어야 이 단위가 완료다. 그전에는 "전부 넣기"로 돌아간다.

## 구현 단계

- [x] Step 1: 설정 골격. `pyproject.toml`의 `db`에 `psycopg[pool]` 추가, `local = ["sentence-transformers>=3"]` extra 추가, `handwritten`·`db` 마커 등록. (FR1.2, NFR4)
- [x] Step 2: 시험 실행 확인. 기존 시험 96개 통과를 확인하고 `.[dev,db,llm]`을 설치한다. 로컬 DB는 `unit-test-instructions.md`의 Docker 명령을 쓴다. `tests/conftest.py`에 DB 준비를 만든다: 임시 스키마를 만들어 `schema.sql`을 적용하고 끝나면 그 스키마만 지운다. `DATABASE_URL`이 없으면 건너뛰고, CI에서는 실패한다. `handwritten` 표시 시험은 건너뛴다. (NFR4)
- [x] Step 3: 데이터 모델 Red. `tests/test_ingest.py`에 열·인덱스 시험을 쓰고 실패 출력을 기록한다. (FR1.1, FR1.3)
- [x] Step 4: 데이터 모델 Green. `schema.sql` 수정. (FR1.1, FR1.3, FR2.3)
  - `facts.fact_key TEXT UNIQUE NOT NULL`
  - `chunks.embed_model TEXT NOT NULL`, `UNIQUE (fact_id, embed_model)`
  - `CREATE EXTENSION pg_trgm`, `chunks.content`의 GIN 인덱스 (hnsw 인덱스는 이미 있음)
- [x] Step 5: 적재 Red. `fact_key`, `ingest`, 임베더 시험. 두 번 적재해도 같음, 제작 전용 사실은 청크가 없음, 다른 모델 벡터가 따로 저장됨, **seed에서 사실이 숨김으로 바뀌면 재적재 때 청크가 지워짐**(회귀). (FR1.1~FR1.3, NFR1)
- [x] Step 6: 적재 Green.
  - `canon.py`: `fact_key(entity_id, statement)`
  - `embeddings.py`: `Embedder`, `FakeEmbedder`(시험용), `BgeM3Embedder`, `OpenAIEmbedder`(1024차원), `make_embedder(name)`
  - `ingest.py`: stages, episodes, entities, facts는 갱신, decisions는 전부 교체, 한 트랜잭션. 청크는 `layer=canon`이고 `reveal_after_seq`가 있는 사실만. `python -m afterwhite.ingest`로 실행
- [x] Step 7: 적재 정리 (시험 통과 유지).
- [x] Step 8: 검색·카드 Red. `excluded_by_limits`, `AllFacts`, `HybridSearch`, `system_card(facts=)`, `react(source=)` 시험. **숨은 문장을 돌려주는 가짜 공급원을 넣어도 카드에 안 들어감**(회귀), 공개 시점 0~8 × 멤버 5, 검색 실패·1초 초과 시 `facts=[]`와 `search_error`. 사람 작성 함수 시험도 여기서 쓴다. (FR2.1~FR2.5, NFR1)
- [x] Step 9: 검색·카드 Green.
  - `canon.py` 또는 `persona.py`: `excluded_by_limits`로 지식 한계 규칙을 한 곳에 모으고 `_member_facts`가 이를 쓴다
  - `retrieval.py`: `FactSource`, `AllFacts`, `HybridSearch`, `make_source("all"|"hybrid")`, 사람 작성 네 함수의 서명
  - `persona.py`: `system_card(..., facts=None)`. 받은 문장은 팬 공개 사실에서 지식 한계를 뺀 집합에 있는 것만 넣는다
  - `broadcast.py`: `react(..., source=None)`, `ReactionResult.search_error`
- [x] Step 10: 검색·카드 정리. 기존 시험 `test_prompt_never_contains_hidden_facts`, `test_no_production_terms_in_prompt`는 손대지 않고 통과해야 한다.
- [x] Step 11: CI. `.github/workflows/test.yml`에 `pgvector/pgvector:pg16` 서비스와 `pytest -q`. 실제 API와 로컬 모델은 쓰지 않는다. (NFR4)
- [x] Step 12: 측정 스크립트 `scripts/measure_retrieval.py`. 검색 p95(NFR2 300ms), 인덱스 유무, `iterative_scan`, `pg_trgm` 한국어 결과, `bge-m3` 지연. 검색 함수를 사람이 쓴 뒤 실행한다.
- [x] Step 13: 문서. `EXPERIMENTS.md`에 설계 변경 한 줄, `code-summary.md`, `traceability.json`.

API 층과 화면 층은 이 단위에 없다.

## 계약과 다르게 하는 것

- `RecordingBackend`를 새로 만들지 않는다. 기존 `FakeBackend`가 이미 `calls`를 남기므로 그대로 쓴다.

## Testing Contract

```json
{
  "version": 1,
  "methodology": "tdd",
  "source": "project",
  "ordering": "테스트를 먼저 쓰고 실패를 확인한 뒤 구현하고 정리한다.",
  "scope": "bugfix",
  "test_strategy": "standard",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "project",
      "text": "- **Methodology**: TDD\n- **Ordering**: 테스트를 먼저 쓰고 실패를 확인한 뒤 구현하고 정리한다.\n- `pytest`가 통과한 상태로만 커밋한다. (출처: 루트 `CLAUDE.md`)"
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Include a targeted regression for the bug or vulnerability.",
      "Keep the existing test suite green."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "tdd",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - Red: write the failing tests and record the failing command output.",
      "Data model / database behavior - Green: implement only enough behavior to pass.",
      "Data model / database behavior - Refactor: improve the implementation while tests stay green.",
      "Repository / data access - Red: write the failing tests and record the failing command output.",
      "Repository / data access - Green: implement only enough behavior to pass.",
      "Repository / data access - Refactor: improve the implementation while tests stay green.",
      "Business logic - Red: write the failing tests and record the failing command output.",
      "Business logic - Green: implement only enough behavior to pass.",
      "Business logic - Refactor: improve the implementation while tests stay green.",
      "API / endpoint - Red: write the failing tests and record the failing command output.",
      "API / endpoint - Green: implement only enough behavior to pass.",
      "API / endpoint - Refactor: improve the implementation while tests stay green.",
      "Frontend behavior - Red: write the failing tests and record the failing command output.",
      "Frontend behavior - Green: implement only enough behavior to pass.",
      "Frontend behavior - Refactor: improve the implementation while tests stay green.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:a760c074faf1d487aad9b854e07883cd78f46639e166bdaecd68a6edba9c1b40",
  "contract_sha256": "sha256:fd95e8f9524970ddc50451efc28dc9d8f7ba907d33403e6db3cfe3f38dd1ede1"
}
```
