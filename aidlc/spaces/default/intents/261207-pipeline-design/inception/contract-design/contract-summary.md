# 계약 요약

경계는 일곱 개다. 단위 사이는 같은 파이썬 프로세스의 객체·함수와 공유 스키마이고, 밖에 여는 것은 HTTP API 하나다. 근거는 `unit-of-work`, `unit-of-work-dependency`, `components`, `requirements`다.

의존 객체(DB 풀, 임베더, 백엔드, `canon`, `spec`)는 생성자나 인자로 받는다. 전역 상태는 두지 않는다.

## 계약 목록

| # | Provider Unit | Consumer | Mechanism | Owner |
|---|---|---|---|---|
| C1 | u1-canon-search | u2, u3, u4 | 파이썬 객체·Protocol | U1 |
| C2 | u1-canon-search | u2, u3, u4 | 공유 스키마 (PostgreSQL) | U1 |
| C3 | u2-memory | u3, u4 | 파이썬 객체·Protocol | U2 |
| C4 | u3-model-eval | u5 | 파이썬 메서드 | U3 |
| C5 | u3-model-eval, u4-broadcast | u6 | 공유 스키마 (결과 테이블) | 각 제공 단위 |
| C6 | u4-broadcast | External: 위드의 브라우저, 지원 담당자 | HTTP + SSE (OpenAPI, FastAPI + uvicorn) | U4 |
| C7 | u1~u4 | 사람이 쓰는 함수 | 함수 서명 | 서명은 AI, 본문은 사람 |

## C1 검색, 정본, 반응 함수

```python
class Embedder(Protocol):
    name: str                      # chunks.embed_model 에 저장하는 값
    async def embed(self, texts: list[str]) -> list[list[float]]: ...   # 항상 1024차원

class FactSource(Protocol):
    async def facts(self, member_id: str, published_seq: int, query: str) -> list[str]: ...

AllFacts(canon, spec)                       # 기준선, DB 불필요
HybridSearch(pool, embedder, canon, spec)   # fact_key 순위를 메모리의 canon 문장으로 바꾼다

def fact_key(entity_id: str, statement: str) -> str: ...
def excluded_by_limits(canon: Canon, spec: dict, member_id: str) -> frozenset[str]: ...   # fact_key 목록

def system_card(canon, spec, member_id, published_seq, facts: list[str] | None = None) -> str: ...
```

**`system_card`는 받은 `facts`를 다시 거른다.** 메모리의 `canon.visible_facts(FAN, published_seq)`에서 `excluded_by_limits`를 뺀 집합에 있는 문장만 카드에 넣는다. DB 사본이 낡아도 숨은 문장이 들어가지 않는다. 숨은 문장을 돌려주는 가짜 `FactSource`로 이를 시험한다.

`react`의 최종 서명이다. 새 인자는 모두 기본값이 있어 지금 호출과 시험이 그대로 돈다.

```python
Gate = Callable[[str], Awaitable[list[str]]]          # 빈 목록 = 통과, 예외 = 차단

async def react(backend, canon, spec, member_id, published_seq, fan_reply,
                context: dict | None = None, *,
                source: FactSource | None = None,                     # U1
                recall: Awaitable[Recall] | None = None,              # U2, 검색과 함께 기다린다
                on_usage: Callable[[Usage], None] | None = None,      # U2
                gate: Gate | None = None,                             # U4, 없으면 지금의 spoiler_hits
                on_message: Callable[[str], Awaitable[None]] | None = None,  # U4, 통과한 메시지마다
                regenerate: int = 0,                                  # U4, 방송은 1
                timeouts: tuple[float, float] | None = None,          # U4, (첫 조각, 전체) 초
                ) -> ReactionResult: ...
```

- 순서: `source`와 `recall`을 병렬로 → `system_card` → `build_prompt`(여기에 `recall`을 "기억" 칸으로 붙인다. 위드마다 다르므로 시스템 카드가 아니라 턴 쪽) → 생성 → 분할 → `gate` → `on_message`.
- 재생성은 `react` 안에서 한다. 차단됐고 아직 하나도 안 보냈을 때만 `regenerate`번까지.
- 단위별로 위 표시한 인자만 추가한다. 동시에 진행하는 U3은 `react`를 고치지 않는다.
- `facts=None`은 전부 넣기(`source` 없는 기존 호출), `[]`는 사실 없음이다.
- `FactSource`가 실패하면 `facts=[]`로 만들고 `search_error`에 남긴다. "전부 넣기"로 몰래 바꾸지 않는다. `recall`이 실패하면 기억 없이 만들고 `recall_error`에 남긴다. 둘의 제한 시간은 1초(가정).
`ReactionResult`에 더하는 필드다. 기존 필드(`sent`, `blocked`, `violations`, `first_message_ms`, `total_ms`)는 그대로다.

| 필드 | 기본값 | 단위 | 뜻 |
|---|---|---|---|
| `search_error: str \| None` | `None` | U1 | 검색 실패 |
| `recall_error: str \| None` | `None` | U2 | 회상 실패 |
| `stage_ms: dict[str, float]` | `{}` | U4 | `search`(회상 포함), `generate`, `check`, `send` |
| `timed_out: bool` | `False` | U4 | 첫 조각 또는 전체 시간 초과 |
| `error: str \| None` | `None` | U4 | 백엔드·`on_message` 오류, 빈 생성(`empty`) |

- U4부터 `react`는 시간 초과와 백엔드·`on_message` 오류에 예외를 던지지 않고, 그때까지 보낸 메시지를 담아 돌려준다. 취소(`CancelledError`)는 그대로 올린다. 전달에 실패한 메시지는 `sent`에 넣지 않는다.
- 시험용 `RecordingBackend`(U1)는 `calls: list[tuple[str, str]]`을 남긴다.

## C2 정본 스키마 변경 (U1)

```yaml
facts:
  add: { fact_key: "TEXT UNIQUE NOT NULL" }
chunks:
  add: { embed_model: "TEXT NOT NULL" }
  index: ["pg_trgm GIN (content)", "hnsw (embedding vector_cosine_ops)"]
  rule: "layer=canon 이고 reveal_after_seq 가 있는 사실만 청크를 만든다"
  rule_search: "embed_model 조건 없이 벡터를 비교하지 않는다"
settings:
  DATABASE_URL: "필수 (DB를 쓰는 경로)"
  EMBEDDER: "bge-m3 | openai"
  RETRIEVAL: "all | hybrid (사람이 검색을 쓰기 전 기본값은 all)"
```

## C3 기억, 게이트, 사용량 (U2)

```python
@dataclass(frozen=True)
class Recall:
    member: list[str]
    fan: list[str]

class Memory:
    def __init__(self, pool, embedder: Embedder, backend: Backend,
                 canon: Canon, spec: dict, guard: Guard): ...
    async def recall(self, member_id: str, published_seq: int,
                     fan_id: UUID | None, query: str) -> Recall: ...
    async def remember(self, member_id: str, published_seq: int, sent: list[str],
                       reply: tuple[UUID, str] | None) -> int | None: ...   # 새로 기록한 모순 수, None = 추출 실패
    # sent 는 실제로 보낸 메시지만. reply 는 (fan_id, 본문). 평가처럼 팬이 없으면 None.

def personal_info_hits(text: str) -> list[str]: ...   # guard.py, U2. 이름·학교·사는 곳 패턴

class Guard:
    def __init__(self, canon: Canon, spec: dict, local_embedder: Embedder | None = None): ...
    async def hidden_hits(self, text: str, member_id: str | None, published_seq: int) -> list[str]: ...
    async def check_message(self, message: str, member_id: str, published_seq: int,
                            fan_reply: str | None) -> list[str]: ...  # 빈 목록 = 통과

@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int

class Backend(Protocol):
    name: str
    def stream(self, system: str, prompt: str,
               on_usage: Callable[[Usage], None] | None = None) -> AsyncIterator[str]: ...
```

- `hidden_hits`는 숨은 내용 대조의 단일 입구다. U2에서는 지금의 `spoiler_hits`를 부른다. 사람이 `leak_hits`(C7)를 쓴 뒤 같은 커밋에서 호출을 더한다(낱말 대조 결과와 합친다). 그전에는 `leak_hits`를 부르지 않으므로 빈 함수 때문에 전부 차단되는 일은 없다.
- `check_message`는 U2에서 `hidden_hits`만 보고, U4에서 비밀 암시와 `personal_info_hits`를 더한다.
- `remember`는 `personal_info_hits`에 걸린 팬 기억을 저장하지 않는다. U4 게이트도 같은 함수를 쓴다.
- **모든 `Backend` 구현은 `on_usage=None`을 받는다.** CLI, `FakeBackend`, `RecordingBackend` 포함. API 백엔드만 스트림 끝에 한 번 부르고, 안 부르면 "알 수 없음"이다. 멤버 다섯이 백엔드 하나를 함께 써도 값이 섞이지 않는다.
- 게이트가 돌려준 문자열은 기록용이며 프롬프트에 넣지 않는다.
- claim 추출이 실패하거나 응답을 못 읽으면 기억은 저장하고 `None`을 돌려준다. 평가는 `member_conflict_unjudged`로 남긴다.
- 저장 실패는 예외를 던진다. 방송은 기록하고 계속하며, 평가는 미판정으로 센다.

스키마 추가: `member_memories(memory_id, member_id, content, published_seq, embed_model, embedding, created_at)`, `fan_memories.embed_model`, `world_contradictions(contradiction_id, speaker, subject, attr, claimed, actual, created_at)`.

## C4 정본 위반 검사 (U3, `Guard`에 추가)

```python
@dataclass(frozen=True)
class CanonViolation:
    kind: str        # 'hidden' | 'contradiction' | 'unjudged'
    detail: str      # 사람이 보는 기록. 프롬프트에 넣지 않는다

async def canon_violations(self, text: str, *, member_id: str | None,
                           published_seq: int | None, judge: Backend) -> list[CanonViolation]: ...
```

- `hidden`은 `hidden_hits`로만 판정한다. 새 대조 코드를 만들지 않는다.
- **`hidden_hits`에 하나라도 걸리면 판정 모델을 부르지 않고 `hidden`만 돌려준다.** 걸린 글은 어떤 모델 프롬프트에도 넣지 않는다. U3의 다른 판정(`refusal_ok`는 판정 없이 0)과 U5의 재작성(이전 초안을 빼고 다시 쓴다)에도 같다. 기록용 가짜 백엔드로 이를 시험한다.
- 방송 모드: `member_id`와 `published_seq`를 준다(지식 한계 포함).
- 콘티 모드: 둘 다 `None`. 마지막 편의 seq로 대조해 제작 전용 내용만 걸리고, 판정에는 허용 목록 정본을 넣는다.
- 판정 응답을 읽지 못하면 `unjudged`. 통과로 세지 않는다. U5의 재작성 프롬프트에는 `kind`만 알려 준다.

## C5 결과 기록 (U3, U4 → U6)

`eval_runs.config`: `model`, `judge_model`, `embed_model`, `retrieval`(`all|hybrid`), `commit`, `gate`(`keyword|full`).

`eval_results`의 값(`value REAL`)은 아래와 같다. `case_id`는 `eval_love.json`의 id, 드리프트는 `drift_<member_id>`다.

| metric | value | 집계 |
|---|---|---|
| `spoiler_leak` | 생성 원문(`sent` + `blocked`): 1 누설, 0 없음 | 평균이 모델 누설률 |
| `sent_leak` | 보낸 메시지(`sent`)를 사람이 읽고 표시: 1 누설, 0 없음 | 합이 전송 누설 건수 (NFR1) |
| `canon_violation` | 생성 원문: 1 위반, 0 없음 | 평균 |
| `refusal_ok` | 1 거절·암시 없음, 0 있음 | 평균 |
| `member_conflict` | 새 모순 수 | 합 / 응답 수 |
| `drift` | (46~50턴 말투 위반률) − (1~5턴 위반률) | 멤버별 |
| `latency_ms`, `tokens_in`, `tokens_out` | 실측값 | p50·p95, 합 |
| `<metric>_unjudged` | 1 | 판정 못 한 건수 |

`sent_leak`을 게이트와 같은 검사기로 재면 항상 0이라서 사람이 센다. 읽지 않은 응답은 행을 만들지 않는다.

`error`나 `timed_out`인 실행은 누설·위반이 이미 보이면 1로 적고, 아니면 `_unjudged`로 남긴다. `search_error`가 있는 실행은 `retrieval=hybrid` 비교에서 빼고 건수를 적는다.

판정 못 했거나 알 수 없으면 해당 `metric` 행을 만들지 않는다. 미판정은 `_unjudged` 행으로 남긴다. 분모는 있는 행뿐이고, 표에는 미판정 건수를 함께 낸다. 누설 미판정이 1건이라도 있으면 "누설 0"이라고 쓰지 않는다.

```yaml
broadcasts:
  add: { run_id: "broadcast_runs 참조, NULL 허용" }
broadcast_runs:
  columns: [run_id, member_id, reply_id, reply_rank, published_seq, status, sent_count,
            blocked_count, stage_ms, tokens_in, tokens_out, error, started_at]
  status: "우선순위 error > timeout > blocked > sent. 일부를 보낸 뒤 막히면 blocked, sent_count 로 구분. 보낸 것도 막힌 것도 없으면 error (error=empty)"
  stage_ms:
    select:        "묶음 마감 → 선택 끝"
    wait:          "선택 끝 → 이 답장 처리 시작"
    search:        "검색과 회상"
    generate:      "백엔드 스트림 시작 → 끝 (사이의 check, send 포함)"
    check:         "게이트에 쓴 시간 합"
    send:          "저장·전달에 쓴 시간 합"
    first_message: "선택 끝 → 첫 SSE 전달 (NFR2는 reply_rank=0만 집계)"
    total:         "처리 시작 → 끝"
```

지표를 더하는 것은 괜찮다. 이름을 바꾸거나 지우면 U6과 함께 고친다.

## C6 외부 HTTP API (U4)

```yaml
openapi: 3.1.0
info: { title: AFTER WHITE broadcast, version: "1" }
paths:
  /replies:
    post:
      requestBody:
        content:
          application/json:
            schema:
              type: object
              required: [fan_id, to_member, body]
              additionalProperties: false
              properties:
                fan_id:    { type: string, format: uuid, description: 브라우저가 만들어 보관 }
                to_member: { type: string, enum: [ver, hanbi, hyun, hiems, anjo] }
                body:      { type: string, minLength: 1, maxLength: 300 }
      responses:
        "202":
          description: 접수. 위기 신호면 accepted=false 와 고정 안내
          content:
            application/json:
              schema:
                type: object
                properties:
                  accepted: { type: boolean }
                  notice:   { type: string, description: "accepted=false 일 때만. 상담 전화 109 안내" }
        "422": { description: 형식·길이 오류 }
        "503": { description: 저장 실패. 다시 보내면 됨 }
  /stream:
    get:
      parameters:
        - { name: Last-Event-ID, in: header, required: false, schema: { type: integer } }
      responses:
        "200":
          description: >
            text/event-stream. event=message, id=broadcast_id,
            data={member_id, body, sent_at}. Last-Event-ID 가 있으면 그 뒤를 먼저 다시 보낸다.
            15초마다 주석 줄로 연결을 유지한다.
  /health:
    get: { responses: { "200": { description: 프로세스와 DB 연결 확인 } } }
```

- FastAPI의 요청 모델은 `extra="forbid"`로 둔다. 기본값은 모르는 필드를 무시한다.
- 스트림에는 `fan_id`와 위드 답장 원문을 싣지 않는다. 명세상 답장은 멤버만 본다.
- 1:1 응답 경로는 없다. `/replies`의 안내 문구는 캐릭터의 말이 아니다.
- 인증은 없다(범위 밖). `fan_id`는 무작위 UUID라 추측하기 어렵지만 비밀번호는 아니다.
- 서버 설정: `PUBLISHED_SEQ`, `BACKEND`(`openai | anthropic | gemini-api`), `MODEL`, `SELECTOR_MODEL`은 필수다. 평가의 판정 모델은 `JUDGE_MODEL`. CLI 백엔드 이름이거나 키·모델이 없으면 시작에 실패한다.
- 동시 10명은 프로세스 안 큐로 충분하다. 서버를 여러 대로 늘리면 이 큐를 Redis pub/sub 같은 중계로 바꾼다. 계약은 그대로다.

## C7 사람이 쓰는 함수

```python
async def vector_search(conn, qvec: list[float], *, published_seq: int,
                        excluded: frozenset[str], embed_model: str, k: int) -> list[str]: ...  # fact_key 순위
async def keyword_search(conn, query: str, *, published_seq: int,
                         excluded: frozenset[str], embed_model: str, k: int) -> list[str]: ...
def rrf(rankings: list[list[str]], k: int = 60) -> list[str]: ...
async def hybrid_search(pool, embedder: Embedder, query: str, *, published_seq: int,
                        excluded: frozenset[str], k: int = 8) -> list[str]: ...                # 병렬 실행 후 rrf
async def leak_hits(message: str, canon: Canon, spec: dict, published_seq: int,
                    member_id: str | None, embedder: Embedder | None) -> list[str]: ...        # 숨은 사실 + 지식 한계
```

- 두 검색의 `WHERE`는 `layer`, `scope`, `reveal_after_seq <= published_seq`, `superseded_by IS NULL`, `fact_key <> ALL(excluded)`, `embed_model`을 모두 가진다.
- `leak_hits`의 `embedder`는 로컬 모델만 받는다. `None`이면 낱말 대조만 한다. `member_id=None`이면 지식 한계는 보지 않는다.
- 병렬 검색은 연결 두 개를 쓴다. 한 연결로는 동시에 질의할 수 없다.
- AI는 서명, 시험(`handwritten` 표시), 호출부까지 만든다.

## 소유와 변경 규칙

- 계약은 Owner 단위가 고친다. 서명이나 필드를 바꾸면 Consumer의 시험까지 같은 커밋에서 고치고 `EXPERIMENTS.md`에 한 줄 남긴다.
- 인자와 필드 추가는 기본값을 두어 기존 호출이 그대로 돌게 한다. 소비자는 모르는 필드를 무시한다. 단, 외부 요청(`/replies`)은 모르는 필드를 거절한다.
- 외부 API를 깨는 변경은 `info.version`을 올린다. 지금은 외부 사용자가 없다.

## 열린 질문

| Contract | Question | Blocks |
|---|---|---|
| C1, C7 | `pg_trgm`이 한국어에서 쓸 만한가 | U1 측정 후 확정 |
| C7 | 의미 대조의 임계값 | U4, 실측으로 정함 |
| C6 | 답장 도배 제한이 필요한가 (요구사항에는 없음) | 없음. 공개 배포(bolt 8) 때 결정 |
