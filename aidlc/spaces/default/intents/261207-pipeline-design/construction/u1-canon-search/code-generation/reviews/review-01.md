## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T09:10:36Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | tests/test_ingest.py > 모듈 상단 `import psycopg` (관련: CLAUDE.md > 명령, README.md 설치·시험 안내) | 프로젝트에 적힌 설치 명령(`.[dev,llm]`, README는 `.[dev]`)에는 `db` extra가 없다. 그대로 설치하고 `pytest -q`를 돌리면 `test_ingest.py` 수집 오류로 전체 시험이 중단된다. `psycopg`를 막고 실행해 `1 error during collection`을 확인했다. DB가 필요 없는 기존 시험까지 돌지 않는다. | `psycopg` import를 DB를 쓰는 도우미 안으로 옮기거나, 설치 안내에 `db`를 넣는다(CLAUDE.md 수정은 사람이 결정). | New |
| R-02 | Major | src/afterwhite/embeddings.py > `BgeM3Embedder._encode` (관련: src/afterwhite/broadcast.py > `react`의 1초 제한) | 모델을 첫 검색 때 읽는데 검색 제한 시간은 1초다. 하이브리드 + `bge-m3`(기본값)에서는 첫 반응이 모델을 읽는 동안 시간 초과가 되어 사실 없이 나갈 가능성이 크다(실제 로딩 시간은 미측정). 시간 초과가 나도 스레드는 계속 돈다. 잠금이 없어 멤버 다섯이 동시에 처음 검색하면 모델을 여러 번 읽을 수 있다. | `hybrid`를 켜기 전에 시작 시 한 번 미리 읽는 경로(예: `embed(["준비"])`)를 두고, 모델 읽기를 잠금으로 한 번만 하게 한다. U4 서버 시작 절차에 넣을 거라면 그렇게 적어 둔다. | New |
| R-03 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/construction/u1-canon-search/code-generation/code-summary.md > 시험 결과 | DB 시험 통과 주장은 이번 검토에서 확인하지 못했다. 127.0.0.1:5433 접속이 거절됐다. DB 없이는 전체 214 passed, 24 skipped, 단위 명령 201 passed, 24 skipped로 총 개수는 요약과 맞는다. CI(PostgreSQL 16)도 아직 돈 적이 없다. | 커밋 전에 시험 DB를 띄워 DB 포함 명령을 한 번 더 돌리고, push 후 CI 결과를 확인한다. | New |
| R-04 | Minor | EXPERIMENTS.md > #7 결과 칸 | "DB 시험은 아직 실행 전"이라고 적혀 있는데 code-summary는 PostgreSQL 17에서 DB 시험 10개가 통과했다고 적는다. 측정 근거 기록이 서로 어긋난다. | #7 결과를 실제 실행 상태(PG17에서 통과, PG16 CI 미확인)로 고친다. | New |
| R-05 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/construction/u1-canon-search/code-generation/traceability.json > FR2.4 | FR2.4(설정으로 "전부 넣기"를 고름)가 OK지만 `RETRIEVAL`을 읽는 호출부가 없다. `make_source`까지만 있다. | 설정을 읽는 일을 맡을 단위(U3 평가 또는 U4 서버)를 적고 FR2.4를 그만큼 Deferred로 표시하거나, 호출부를 추가한다. | New |
| R-06 | Minor | tests/test_retrieval.py > `test_hybrid_search_uses_two_connections_and_returns_k` | `hybrid_search` 시험은 공개 시점 8만 본다. 사람이 쓴 병렬 검색이 `published_seq`를 두 검색 중 하나에 잘못 넘겨도 통과한다. 카드는 메모리 재필터가 막지만, "검색 결과에 숨은 사실 0건"(NFR1)은 이 함수 수준에서 확인되지 않는다. | 낮은 공개 시점(예: 0, 3)에서도 `hybrid_search` 결과가 공개 사실 안에 있는지 확인하는 `handwritten` 시험을 더한다. | New |
| R-07 | Minor | scripts/measure_retrieval.py > `VECTOR_MODES` | `enable_seqscan = off`만으로는 hnsw 인덱스를 쓴다는 보장이 없다. 필터와 조인이 있어 플래너가 btree 경로를 고를 수 있고, 그러면 hnsw와 `iterative_scan` 비교값이 의미가 없다. 스크립트는 실행 계획을 확인하지 않는다(검색 SQL이 아직 없어 미검증). | 모드마다 `EXPLAIN`으로 실제 사용한 인덱스를 함께 출력한 뒤 결과를 기록한다. | New |
| R-08 | Minor | src/afterwhite/persona.py > `system_card`의 빈 사실 문구 | 검색이 실패하거나 시간 초과면 카드에 "아직 아무것도 공개되지 않았다"가 들어간다. 8편까지 공개된 상태에서는 사실이 아니며, 멤버가 이미 한 이야기를 모르는 것처럼 반응할 수 있다. | `facts=[]`일 때의 문구를 "지금은 세계 이야기를 하지 않는다"처럼 공개 여부를 단정하지 않는 말로 바꿀지 사람이 정한다. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `.venv/bin/python -m pytest -q` (DB 없음) | 214 passed, 24 skipped | 통과. 건너뜀은 DB 시험 10개와 `handwritten` 14개 |
| 단위 시험 명령 (DB 없음) | 201 passed, 24 skipped | 통과 |
| `test_ingest.py` (DB 포함, 127.0.0.1:5433) | 접속 거절로 DB 시험 setup 오류 | 시험 DB가 꺼져 있음. 코드 결함이 아니며 DB 동작은 이번에 미확인 |
| 전체 시험 (`psycopg` 차단) | 수집 오류 1건으로 중단 | 첫 번째 Major의 근거 |

### Summary

Critical은 없다. 검색 결과를 메모리 정본으로 다시 거르는 구조는 DB 사본이 낡아도 카드에 숨은 사실이 들어가지 않게 한다. 승인 전에 볼 것은 문서대로 설치하면 시험이 중단되는 문제와, `hybrid`를 켤 때의 `bge-m3` 첫 로딩이다. 사람이 쓰는 함수 네 개는 비어 있으므로 이 단위는 아직 완료가 아니다.
