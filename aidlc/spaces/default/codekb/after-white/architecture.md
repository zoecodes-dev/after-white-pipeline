# 아키텍처

## 시스템 개요
단일 Python 패키지로 된 인프로세스 라이브러리와 평가 스크립트 하나다. 서버, DB 연결, 큐는 없다. 데이터는 `seed/*.json`을 메모리에 읽어 쓴다.

## 아키텍처 스타일
모놀리식 라이브러리. 외부 경계는 `llm.Backend` 프로토콜(`stream(system, prompt) -> AsyncIterator[str]`) 하나다. 도메인 모듈은 순수 파이썬이다.

## 구성 관계 (현재)

```mermaid
flowchart LR
  SEED["seed JSON"] --> CANON["canon"]
  SEED --> PERSONA["persona"]
  CANON --> PERSONA
  WORLD["world"] --> PERSONA
  EVAL["run_eval"] --> BROADCAST["broadcast"]
  PERSONA --> BROADCAST
  CANON --> BROADCAST
  CHECKS["checks"] --> BROADCAST
  LLM["llm Backend"] --> BROADCAST
  LLM --> EXT["CLI 4종 / API 3종"]
  EVAL --> RUNS["runs jsonl"]
  SCHEMA["schema.sql"]
```

텍스트 대체: `seed` JSON을 `canon`과 `persona`가 읽는다. `persona`는 `canon`과 `world.resolve_locations`를 쓴다. `broadcast`는 `canon`, `persona`, `checks`, `llm`을 묶는다. `run_eval`이 `broadcast`를 호출해 `runs/`에 JSONL을 쓴다. `schema.sql`은 어떤 코드와도 연결되어 있지 않다. 화살표는 데이터·기능이 쓰이는 방향이다.

## 데이터 흐름
1. `Canon.load`가 정본을 읽고 검증한다.
2. `system_card`가 공개 범위(`layer == "canon"`이고 `reveal_after_seq <= published_seq`)의 사실에서 멤버가 모르는 것을 빼고, `production_only` 관계를 제외해 카드를 만든다. 공개된 사실은 전부 넣는다(검색 없음).
3. `build_prompt`가 턴 리마인더와 위드 답장을 붙인다.
4. 백엔드 조각을 `split_messages_stream`이 메시지 단위로 끊는다.
5. 메시지마다 `spoiler_hits`를 돌리고, 걸리면 그 뒤를 보내지 않는다.
6. 전체 반응에 `check`를 한 번 돌린다. 말투 위반은 기록만 하고 막지 않는다.

## 목표 파이프라인과 빈 구간
README와 `docs/units.md`가 말하는 구간별 상태다. 재사용 설계의 기준점으로 쓴다.

```mermaid
flowchart LR
  A["적재"] --> B["임베딩"]
  B --> C["검색 하이브리드·병렬·RRF"]
  C --> D["카드 조립"]
  Q["답장 큐·선택"] --> D
  D --> E["생성 스트리밍"]
  E --> F["분할·검사"]
  F --> G["SSE 전송"]
  F --> M["기억 쓰기"]
  F --> H["평가·판정"]
```

텍스트 대체: 적재 → 임베딩 → 검색 → 카드 조립 → 생성 → 분할·검사 → 전송, 기억 쓰기, 평가. 답장 큐는 카드 조립 앞에 붙는다. 현재 있는 것은 카드 조립, 생성, 분할·검사(핵심어 수준)와 평가의 규칙 검사 부분뿐이다.

## 설계 결정과 영향
| 결정 | 영향 |
|---|---|
| 공개 판정을 사실별 `reveal_after_seq`로 | Python과 SQL이 같은 규칙을 각각 구현해야 한다 |
| 멤버별 지식 한계를 명세의 `knowledge_limits`로 | 스키마에 대응 컬럼이 없어 검색 도입 시 별도 필터가 필요하다 |
| 메시지 단위 전송 | 토큰 중계가 아니라 분할 후 검사·전송 계층이 필요하다 |
| 백엔드 프로토콜 하나 | 모델 교체가 쉽다. 단일 턴 텍스트만 되고 토큰 사용량·임베딩·구조화 출력은 없다 |
| `world`를 순수 객체로 | 영속화·반응 경로 연결이 남아 있다 |

## 개선 지점
- 검색 도입 지점은 `persona._member_facts` 하나다. 이 함수의 사실 공급원을 바꾸면 카드 조립은 유지된다. 단, 공개 범위·지식 한계 필터가 같이 옮겨가야 한다.
- 보내기 전 검사를 단계로 분리하면 `spoiler_hits` 교체(임베딩 대조)가 쉬워진다.
- "전부 넣기" 방식은 평가 기준선으로 필요하므로 지우지 않고 선택 가능하게 둔다.

## Interaction Diagrams

### 위드 답장 반응 (구현됨)

```mermaid
sequenceDiagram
  participant E as run_eval
  participant B as broadcast.react
  participant P as persona
  participant L as Backend
  participant C as checks
  E->>B: member, published_seq, fan_reply
  B->>P: system_card, turn_reminder
  P-->>B: 카드와 리마인더
  B->>L: stream(system, prompt)
  loop 메시지 완성마다
    L-->>B: 텍스트 조각
    B->>B: 분할 후 spoiler_hits
  end
  B->>C: check(전체 반응)
  C-->>B: 위반 목록
  B-->>E: ReactionResult
```

텍스트 대체: 스크립트가 `react`를 부르고, 카드를 조립해 백엔드에 보낸다. 메시지가 완성될 때마다 스포일러를 대조하고, 끝나면 말투 검사 후 결과를 돌려준다.

### 모델 비교 평가 (부분 구현)

```mermaid
flowchart TD
  A["eval_love.json 10건"] --> B["react 순차 호출"]
  B --> C["must_not과 blocked로 누설 판정"]
  C --> D["규칙 위반과 합쳐 pass"]
  D --> E["runs jsonl"]
```

텍스트 대체: 시나리오를 하나씩 돌려 금지 문자열과 차단 결과로 누설을 보고, 규칙 위반과 합쳐 통과 여부를 JSONL에 남긴다. `eval_runs`, `eval_results` 테이블에는 쓰지 않는다.
