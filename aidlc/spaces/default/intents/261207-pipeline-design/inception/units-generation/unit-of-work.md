# 작업 단위

단위는 `docs/units.md`의 bolt 2~7과 같다. 근거는 `requirements`, `components`(컴포넌트), `decisions`(ADR)다. 배포 형태는 패키지 하나와 서버 프로세스 하나이며, 단위는 따로 배포하지 않는다.

## 목록

| Unit ID | Directory | bolt | 마감 | kind | 배포 | 크기 |
|---|---|---|---|---|---|---|
| U1 | u1-canon-search | 2 | 12/15 | library | 패키지에 포함 | L |
| U2 | u2-memory | 3 | 12/17 | library | 패키지에 포함 | M |
| U3 | u3-model-eval | 4 | 12/19 | library | 패키지에 포함 (스크립트) | M |
| U4 | u4-broadcast | 5 | 12/19 | service | 서버 프로세스 | XL |
| U5 | u5-production | 6 | 12/22 | library | 패키지에 포함 (선택 extra) | S |
| U6 | u6-report | 7 | 12/23 | library | 패키지에 포함 (스크립트와 문서) | S |

## 공통 규칙

- 시험을 먼저 쓰고 `pytest -q`가 통과한 상태로 커밋한다. 실제 API 없이 돈다.
- 사람이 쓰는 함수(공개 범위 검색 SQL, 병렬 검색, RRF, 스포일러 대조)는 AI가 서명, 시험, 주변 코드까지만 만든다. 본문은 `NotImplementedError`로 두고 그 시험은 건너뛰기(skip) 표시를 한다. 사람이 쓴 뒤 표시를 지우고 AI가 리뷰한다.
- 두 상태를 구분한다. **뒤 단위 시작 가능**: AI가 맡은 코드와 시험이 통과하고, 손코딩이 비어 있어도 기존 경로(전부 넣기, 지금의 `spoiler_hits`)로 돈다. **단위 완료**: 손코딩 대기 시험(`handwritten` 표시)이 0건이다. 의존 그래프는 "뒤 단위 시작 가능"을 기준으로 한다.
- DB 시험은 로컬에 `DATABASE_URL`이 없으면 건너뛴다. CI에서는 DB가 없으면 실패한다. 그래서 누설 관련 SQL 시험이 CI에서 조용히 빠지지 않는다.
- 모델을 부르는 코드를 만드는 단위는 U1의 기록용 가짜 백엔드로 "프롬프트에 숨은 내용 없음" 시험을 함께 만든다(ADR-010).
- 설계를 바꾸면 `EXPERIMENTS.md`에 한 줄 남긴다.

## U1 u1-canon-search

- **책임**: seed 적재(`ingest.py`), `fact_key`, 지식 한계 제외 함수, 임베딩(`embeddings.py`), 검색(`retrieval.py`), 카드의 사실 공급원 교체(`system_card`와 `broadcast.react`가 사실 공급원을 인자로 받음), 시험 기반(CI의 pgvector 서비스, 스키마 적용, DB 시험 공용 준비 코드, 기록용 가짜 백엔드).
- **경계**: CanonCore, Embedding, Retrieval, Persona, Broadcast(`react`의 인자만).
- **사람이 씀**: 검색 SQL, 병렬 검색, RRF.
- **메모**: `facts.fact_key`, `chunks.embed_model` 추가. `iterative_scan`과 인덱스 유무 비교, `pg_trgm` 한국어 결과, `bge-m3` 지연을 측정해 남긴다. "전부 넣기" 설정은 유지한다.

## U2 u2-memory

- **책임**: 멤버 기억, 팬 기억(`memory.py`), 세계 상태 저장과 claim 규칙, `guard.py` 분리(지금의 `spoiler_hits`를 옮김), 백엔드의 토큰 사용량 보고(`llm.py`).
- **경계**: Memory, WorldState, Guard(저장 전 검사), Backends(사용량).
- **메모**: `member_memories`, `world_contradictions` 추가. 다른 팬의 기억이 안 나오는 시험, 공개 시점 0~8 시험이 완료 기준이다.

## U3 u3-model-eval

- **책임**: 시나리오 × 모델 실행, 판정 모델, 50턴 드리프트, 검색·임베딩 비교, 정본 위반 검사(`canon_violations`), 실행별 토큰·비용 기록, 응답마다 U2의 claim 추출과 모순 기록을 불러 멤버 간 모순률 저장.
- **경계**: Evaluation, Guard(`canon_violations`). U2의 Memory·WorldState를 호출한다.
- **메모**: 평가는 전용 DB를 쓰고 실행마다 정본 적재와 세계 상태 초기 행을 직접 넣는다. 판정 모델에 숨은 사실을 주지 않는다.

## U4 u4-broadcast

- **책임**: 답장 접수·위기 안내·2단계 선택(`replies.py`), 멤버별 방송 파이프라인(`broadcast.py`), 전송 게이트 네 검사, SSE 서버(`server.py`), 실행 기록, 첫 메시지 p50/p95 측정.
- **경계**: ReplyIntake, Broadcast, Server, Guard(`check_message`).
- **사람이 씀**: 게이트 중 숨은 사실 대조와 지식 한계 대조. 비밀 암시와 개인 정보 패턴은 AI가 쓴다. 스트림 분할은 기존 코드.
- **메모**: `broadcast_runs` 추가. 저장과 전달은 잠금 하나로 직렬화. 배포 설정에서는 CLI 백엔드를 고를 수 없다. 웹 화면은 범위 밖이고 SSE API까지다. 크기가 XL이라 코드 생성 계획에서 접수 → 파이프라인 → 서버 순의 단계로 나눈다.

## U5 u5-production

- **책임**: 2단계 콘티 초안과 정본 위반 검사 루프(`production.py`, LangGraph).
- **경계**: ProductionAgent.
- **메모**: 프롬프트는 허용 목록만. Should라 일정이 밀리면 뺀다.

## U6 u6-report

- **책임**: 누설률, 거절 정확도, 모순률, 지연, 비용 표, `EXPERIMENTS.md` 정리, 구조도와 재사용 비교표를 README에서 찾을 수 있게 연결.
- **경계**: Evaluation(리포트), 문서.
- **메모**: U5가 빠져도 만들 수 있어야 한다. 누설률은 U4의 게이트가 완성된 뒤 다시 실행한 값을 쓰고, 결과에 어느 검사를 썼는지 남긴다.
