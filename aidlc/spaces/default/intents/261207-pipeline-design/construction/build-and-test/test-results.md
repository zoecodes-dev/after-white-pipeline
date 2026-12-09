# 시험 결과

실행일 2026-12-09, Python 3.12.16, 로컬 PostgreSQL 17 + pgvector(포트 5433). 실제 모델과 API는 부르지 않았다.

## 빌드

| 명령 | 결과 |
|---|---|
| `.venv/bin/python -m compileall -q src scripts tests` | 성공, 출력 없음 |
| `import afterwhite, afterwhite.server, afterwhite.production, afterwhite.report` | 성공 |

## 단위별 시험 명령 (각 단위의 `unit-test-instructions.md`, DB 포함)

| 단위 | 통과 | 건너뜀 | 실패 |
|---|---|---|---|
| u1-canon-search | 231 | 14 | 0 |
| u2-memory | 323 | 11 | 0 |
| u3-model-eval | 183 | 11 | 0 |
| u4-broadcast | 350 | 11 | 0 |
| u5-production(DB 없이) | 133 | 11 | 0 |
| u6-report | 121 | 0 | 0 |

단위 명령끼리 시험 파일이 겹쳐 합계는 의미가 없다.

## 전체 시험 (통합)

| 명령 | 통과 | 건너뜀 | 실패 |
|---|---|---|---|
| `DATABASE_URL=... pytest -q -rs` | 586 | 25 | 0 |
| `pytest -q` (DB 없이, u6 수정 때 측정) | 526 | 85 | 0 |

건너뛴 25건은 모두 `handwritten`이다: `guard.leak_hits` 11건과 `retrieval.py`의 검색 함수 14건. 사람이 본문을 쓸 때까지 건너뛴다.

## 커버리지

프로젝트 전체 커버리지 하한은 없다(Testing Contract는 TDD, 새 시험 하한은 bugfix 범위의 회귀 시험과 기존 시험 통과). 커버리지 도구는 쓰지 않았다.

## 실패와 확인되지 않은 것

명령 실패는 없다. 아래는 이 단계에서 확인할 수 없어 `Unverified`다. 고칠 수 있는 지점이 이 단계나 생성된 코드에 없다.

| 대상 | 이유 | 고칠 사람과 방법 |
|---|---|---|
| FR2.1, FR2.3, NFR1(검색 결과) | `retrieval.py`의 `vector_search`, `keyword_search`, `rrf`, `hybrid_search`는 사람이 직접 쓰는 함수다(프로젝트 규칙). 시험 14건이 건너뛰어졌다 | 사람이 본문을 쓰고 표시를 지운 뒤 DB 포함 명령으로 돌린다 |
| NFR1(전송 게이트의 의미 대조) | `guard.leak_hits`도 사람이 쓴다. 지금은 낱말 대조만 하고 서버는 `ALLOW_KEYWORD_GATE=1` 없이는 열리지 않는다. 시험 11건이 건너뛰어졌다 | 위와 같다 |
| NFR2 | 첫 메시지 p50 3초, p95 6초는 실제 API 백엔드와 동시 시청자 10명으로 재야 한다. 이 환경에는 키가 없고, 계획의 뒤 단계 중 성능 검증을 맡는 단계가 없다 | 사람이 `scripts/measure_broadcast.py`를 API 키로 돌려 값을 넣는다 |
| NFR3(월 비용) | 월 2만 원 이내는 실제 사용량이 있어야 안다. 기록 장치(토큰, 단가, 총비용)는 시험으로 확인했다 | 평가와 방송을 실제로 돌린 뒤 `scripts/report.py`의 표로 확인한다 |

가짜 모델 수치는 지연이나 비용이 아니다.

## 결정

2026-12-09, 사람이 "Accept failure"를 골랐다. 위 네 가지는 `Unverified`로 남기고 승인 단계로 넘어간다. 고칠 길이 없어 되돌아가기(loop-back)는 하지 않았다(0/3).

## Loop-Back Log

없음. 고칠 원인이 생성된 코드나 시험 설정에 없어 되돌아가지 않았다.
