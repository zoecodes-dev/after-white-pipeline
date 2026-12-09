# 컴포넌트 설계: AFTER WHITE 파이프라인

파이썬 패키지 하나 안에 컴포넌트 13개를 둔다. 기존 모듈 6개는 유지하고, 나머지를 옆에 붙인다. 근거는 `requirements`(FR·NFR), codekb의 `architecture`와 `component-inventory`다. 결정과 대안, `beauty_selection` 재사용 비교표는 `decisions.md`에 있다.

```yaml
components:
  - name: CanonCore
    summary: 정본 로딩, 공개 범위 규칙, DB 적재 (canon.py 확장 + ingest.py 신규)
    behaviour: >
      기준은 seed JSON이다. 실행 중 카드와 게이트는 JSON을 메모리에 읽어 쓰고, DB는 검색용 사본이다.
      정본 테이블과 청크에 쓰는 것은 ingest.py뿐이다. 사실의 고정 키 fact_key는 entity_id와 문장의 해시이며
      canon.py가 계산한다(seed는 바꾸지 않는다). 두 번 적재하면 fact_key로 갱신하고, seed에서 사라진 사실과 청크는 지운다.
      결정 로그는 한 트랜잭션에서 전부 지우고 다시 넣는다.
      청크는 layer가 canon이고 reveal_after_seq가 있는 사실만 만든다. 제작 전용 사실과 결정 로그는 청크도 임베딩도 만들지 않는다.
      지식 한계는 excluded_by_limits(member_id) 함수 하나가 fact_key 목록으로 바꾸고, 검색과 "전부 넣기"가 함께 쓴다.
      published_seq는 여기서 정하지 않고 호출자(서버 설정, 평가 인자)가 넘긴다.
    responsibilities:
      - 공개 범위와 지식 한계 규칙
      - 정본 적재와 청크 생성 (두 번 실행해도 같음)
    depends_on:
      - { component: Embedding, interaction: 적재할 때 청크 임베딩, style: sync }
    dependents:
      - { component: Persona, interaction: 공개 사실과 멤버 정보 }
      - { component: Retrieval, interaction: 공개 범위 규칙과 지식 한계 제외 목록 }
      - { component: Guard, interaction: 말하면 안 되는 사실 목록 }
      - { component: Broadcast, interaction: 방송 시작 시 정본 }
      - { component: Evaluation, interaction: 누설 판정 기준 }
      - { component: ProductionAgent, interaction: 비밀이 아닌 정본 }
    external_dependencies:
      - { name: PostgreSQL pgvector, kind: database, purpose: 정본 사본과 청크 저장 }
    entities:
      - { name: Stage, identifier: stage_no, attributes: [name, summary] }
      - { name: Episode, identifier: episode_code, attributes: [seq, title, focus_member, published_at] }
      - { name: CanonEntity, identifier: entity_id, attributes: [kind, name, aliases, attrs] }
      - { name: Fact, identifier: fact_key, attributes: [statement, layer, reveal_after_seq, superseded_by] }
      - { name: CreativeDecision, identifier: decision_id, attributes: [decision, reason, rejected, affects] }
      - { name: PersonaSpec, identifier: spec_version, attributes: [spec] }
      - name: Chunk
        identifier: chunk_id
        attributes: [scope, content, reveal_after_seq, embed_model, embedding]
        references:
          - { entity: Fact, owned_by: CanonCore, relationship: 청크는 사실 하나에서 나온다 }

  - name: WorldState
    summary: 시간, 날씨, 위치, 사건, 멤버 간 모순 (기존 world.py)
    behaviour: >
      다섯 멤버가 같은 상태를 읽는다. 서버를 시작할 때 테이블이 비어 있으면 명세와 published_seq로 초기 행을 넣는다.
      위치는 저장된 값을 읽지 않고 매번 resolve_locations(spec, published_seq)로 계산한다(지금 코드와 같음).
      member_state에서 읽는 것은 awake, doing뿐이다. 평가는 전용 DB를 쓰고 실행마다 비워 방송 상태와 섞지 않는다.
      claim 규칙: 말한 멤버 자신의 awake, doing은 새 상태로 갱신한다. 위치는 이야기가 정하므로 갱신하지 않는다.
      위치가 상태와 다르거나 다른 멤버에 대한 말이 상태와 다르면 덮어쓰지 않고 모순으로 저장한다.
      사건도 reveal_after_seq 규칙을 따른다.
    responsibilities:
      - 공유 세계 상태의 초기화와 저장
      - 모순 검사와 기록
    depends_on: []
    dependents:
      - { component: Persona, interaction: 지금 있는 곳 }
      - { component: Memory, interaction: claim 반영 }
    external_dependencies:
      - { name: PostgreSQL, kind: database, purpose: 세계 상태와 모순 저장 }
    entities:
      - { name: WorldContradiction, identifier: contradiction_id, attributes: [speaker, subject, attr, claimed, actual, created_at] }
      - { name: WorldClock, identifier: id, attributes: [time_of_day, weather] }
      - { name: MemberState, identifier: member_id, attributes: [location, awake, doing] }
      - { name: MemberEvent, identifier: event_id, attributes: [summary, participants, perspectives, reveal_after_seq] }

  - name: Backends
    summary: LLM 호출 어댑터 (기존 llm.py)
    behaviour: >
      stream(system, prompt) 하나가 경계다. 배포 설정에서는 API 키 백엔드만 고를 수 있고, CLI 백엔드는 본인 테스트 전용이다.
      API 백엔드는 토큰 사용량을 알려야 한다(NFR3).
    responsibilities:
      - 모델 교체
      - 호출 제한 시간과 사용량
    depends_on: []
    dependents:
      - { component: Broadcast, interaction: 반응 생성 }
      - { component: ReplyIntake, interaction: 답장 최종 선택 }
      - { component: Memory, interaction: 요약과 claim 추출 }
      - { component: Evaluation, interaction: 생성과 판정 }
      - { component: ProductionAgent, interaction: 콘티 초안 }
      - { component: Guard, interaction: 공개 정본과의 모순 판정 }
    external_dependencies:
      - { name: OpenAI API, kind: third-party-api, purpose: 생성, 선택, 판정 }
    entities: []

  - name: Embedding
    summary: 임베딩 모델 교체 (신규)
    behaviour: >
      bge-m3(로컬)와 OpenAI를 1024차원으로 맞춰 설정으로 바꾼다. 벡터에는 모델 이름을 함께 저장하고,
      검색은 같은 모델의 벡터만 본다. 테스트는 가짜 임베더를 쓴다.
    responsibilities:
      - 텍스트를 벡터로
    depends_on: []
    dependents:
      - { component: CanonCore, interaction: 청크 임베딩 }
      - { component: Retrieval, interaction: 질의 임베딩 }
      - { component: Memory, interaction: 기억 임베딩 }
      - { component: Guard, interaction: 메시지 대조 }
    external_dependencies:
      - { name: bge-m3, kind: other, purpose: 로컬 임베딩 }
      - { name: OpenAI API, kind: third-party-api, purpose: API 임베딩 }
    entities: []

  - name: Retrieval
    summary: 멤버가 말해도 되는 사실 고르기 (신규, 핵심 함수는 사람이 작성)
    behaviour: >
      방식 두 가지를 같은 모양으로 제공한다: 하이브리드(벡터+키워드 병렬 검색 후 RRF)와 전부 넣기(기준선).
      layer, scope, reveal_after_seq, superseded_by, 지식 한계 제외 목록(fact_key), 임베딩 모델을 한 WHERE에서 거른다.
      키워드 쪽은 pg_trgm으로 시작하고 한국어 결과는 bolt 2에서 확인한다. 제작 층을 읽는 함수는 여기에 두지 않는다.
    responsibilities:
      - 공개 범위 검색
    depends_on:
      - { component: CanonCore, interaction: 지식 한계를 fact_key 제외 목록으로 변환, style: sync }
      - { component: Embedding, interaction: 질의 임베딩, style: async }
    dependents:
      - { component: Broadcast, interaction: 반응에 넣을 사실 }
      - { component: Evaluation, interaction: 검색 방식 비교 }
    external_dependencies:
      - { name: PostgreSQL pgvector, kind: database, purpose: 검색 }
    entities: []

  - name: Persona
    summary: 시스템 카드와 턴 리마인더 조립 (기존 persona.py)
    behaviour: >
      사실 목록을 인자로 받는다. 직접 검색하지 않는다. 제작 전용 관계와 숨은 사실은 카드에 넣지 않는다.
      팬 기억은 비개인 맥락만 별도 칸에 넣는다.
    responsibilities:
      - 프롬프트 조립
    depends_on:
      - { component: CanonCore, interaction: 멤버 이름과 공개 사실, style: sync }
      - { component: WorldState, interaction: 멤버 위치, style: sync }
    dependents:
      - { component: Broadcast, interaction: 카드 조립 }
    entities: []

  - name: Guard
    summary: 보내기 전 게이트, 정본 위반 검사, 말투 검사 (guard.py 신규 + 기존 checks.py)
    behaviour: >
      전송 게이트(check_message)는 member_id, published_seq, 위드 답장을 받아 메시지마다 코드로만 네 가지를 막는다:
      (1) 팬에게 숨은 사실, (2) 팬은 알아도 이 멤버는 모르는 지식 한계 사실, (3) 비밀이 있음을 확인해 주는 말
      (거절·회피 표현 패턴 목록), (4) 이번 답장의 이름·학교·사는 곳 되풀이(패턴으로 뽑은 구절 대조).
      숨은 사실의 의미 대조는 로컬 임베딩만 써서 밖으로 보내지 않는다. 검사 자체가 실패하면 차단이다.
      정본 위반 검사(canon_violations)는 별도 함수다: 숨은 사실 대조는 코드로, 모순 여부는 비밀이 아닌 정본만 넣은 모델 판정으로 한다.
      방송 반응은 published_seq 기준으로 대조한다. 콘티 초안은 제작 전용 사실(layer가 production이거나 reveal_after_seq가 없음)만
      대조하고, 모델 판정에는 ProductionAgent의 허용 목록과 같은 정본을 넣는다.
      말투와 버릇 검사는 기록만 하는 참고 지표다. 차단된 문장과 걸린 핵심어는 어떤 프롬프트에도 다시 넣지 않는다.
    responsibilities:
      - 누설 게이트 (사람이 작성)
      - 정본 위반 검사
      - 말투 참고 지표
    depends_on:
      - { component: CanonCore, interaction: 말하면 안 되는 사실 목록, style: sync }
      - { component: Embedding, interaction: 로컬 의미 대조, style: async }
      - { component: Backends, interaction: 공개 정본과의 모순 판정, style: async }
    dependents:
      - { component: Broadcast, interaction: 메시지 검사 }
      - { component: ProductionAgent, interaction: 정본 위반 검사 }
      - { component: Evaluation, interaction: 누설과 정본 위반 판정 }
      - { component: Memory, interaction: 저장 전 검사 }
    entities: []

  - name: Memory
    summary: 멤버 기억과 팬 기억 (신규)
    behaviour: >
      멤버 기억의 입력은 실제로 보낸 메시지뿐이다. 만든 시점의 published_seq를 갖고, 그보다 이른 공개 시점에서는 꺼내지 않는다.
      팬 기억의 입력은 반응한 답장(fan_id, 본문)이다. 선택되지 않았거나 위험 신호인 답장은 저장하지 않는다.
      반응을 보낸 뒤 비개인 맥락을 뽑고, Guard를 통과한 것만 fan_id와 member_id로 격리해 저장한다.
      이름, 학교, 사는 곳은 저장 전에 거른다. 저장 실패는 기록만 하고 방송을 멈추지 않는다.
    responsibilities:
      - 저장 기준, 요약, 최근성 점수
      - claim 추출
    depends_on:
      - { component: Embedding, interaction: 기억 임베딩, style: async }
      - { component: Backends, interaction: 요약과 claim 추출, style: async }
      - { component: WorldState, interaction: claim 반영, style: sync }
      - { component: Guard, interaction: 저장 전 검사, style: async }
    dependents:
      - { component: Broadcast, interaction: 회상과 저장 }
    external_dependencies:
      - { name: PostgreSQL pgvector, kind: database, purpose: 기억 저장 }
    entities:
      - name: FanMemory
        identifier: memory_id
        attributes: [member_id, content, salience, embedding, created_at, last_used_at]
        references:
          - { entity: Fan, owned_by: ReplyIntake, relationship: 팬 기억은 위드 한 명의 것 }
      - name: MemberMemory
        identifier: memory_id
        attributes: [member_id, content, published_seq, embedding, created_at]
        references:
          - { entity: BroadcastMessage, owned_by: Broadcast, relationship: 보낸 메시지에서 만든다 }

  - name: ReplyIntake
    summary: 위드 답장 접수, 위기 신호 분리, 반응할 답장 선택 (신규)
    behaviour: >
      길이 제한(300자, 가정)을 넘으면 거절한다. 위기 신호가 보이면 risky로 저장하고 대기열에 넣지 않으며,
      접수 응답으로 그 위드에게만 고정 안내(상담 전화 109)를 돌려준다.
      선택은 2단계다: 규칙 점수(중복 제거, 길이, 최근 반응 못 받은 위드 우선)로 후보 8개, 작은 모델이 그중 최대 3개를 고른다.
      모델은 후보 번호만 답할 수 있고, 2초 안에 답이 없거나 형식이 틀리면 규칙 상위를 쓴다.
      답장은 지시가 아니라 인용문으로 감싸 넣는다.
    responsibilities:
      - 접수, 대기열, 선택
    depends_on:
      - { component: Backends, interaction: 후보 최종 선택, style: async }
    dependents:
      - { component: Server, interaction: 답장 접수 }
      - { component: Broadcast, interaction: 선택된 답장 가져가기 }
    external_dependencies:
      - { name: PostgreSQL, kind: database, purpose: 답장 저장 }
    entities:
      - { name: Fan, identifier: fan_id, attributes: [handle, created_at] }
      - { name: FanReply, identifier: reply_id, attributes: [to_member, body, risky, received_at] }

  - name: Broadcast
    summary: 멤버별 반응 파이프라인 (기존 broadcast.py 확장)
    behaviour: >
      멤버마다 asyncio 작업과 대기열을 따로 둔다. 선택된 답장 하나당 생성 한 번이며, 한 멤버 안에서는 차례로 처리한다.
      그래서 한 위드의 기억은 그 위드의 반응 프롬프트에만 들어간다.
      검색과 기억 회상을 병렬로 하고, 카드를 조립해 스트리밍 생성하고, 메시지가 완성될 때마다 Guard를 거쳐 통과한 것만 내보낸다.
      저장과 시청자 전달은 잠금 하나 안에서 차례로 해 broadcast_id 순서와 전송 순서를 맞춘다.
      published_seq는 Server 설정이나 평가 인자로 받는다.
      차단되면: 아직 하나도 안 보냈을 때만 1회 다시 생성하고, 그 외에는 조용히 멈춘다. 대체 문장은 보내지 않는다.
      제한 시간(첫 조각 6초, 전체 20초, 가정)을 넘기면 기록하고 끝낸다.
      생성 한 번마다 BroadcastRun 한 행을 남긴다. 전부 차단되거나 시간 초과여도 남는다(단계별 시간, 차단 건수, 토큰, 오류).
    responsibilities:
      - 오케스트레이션
      - 보낸 메시지 기록
    depends_on:
      - { component: ReplyIntake, interaction: 선택된 답장, style: async }
      - { component: Retrieval, interaction: 사실 검색, style: async }
      - { component: Memory, interaction: 회상과 저장, style: async }
      - { component: Persona, interaction: 카드 조립, style: sync }
      - { component: Backends, interaction: 스트리밍 생성, style: async }
      - { component: Guard, interaction: 보내기 전 검사, style: async }
      - { component: CanonCore, interaction: 방송 시작 시 정본, style: sync }
    dependents:
      - { component: Server, interaction: 방송 이벤트 구독 }
      - { component: Evaluation, interaction: 시나리오 실행 }
    external_dependencies:
      - { name: PostgreSQL, kind: database, purpose: 보낸 메시지 저장 }
    entities:
      - name: BroadcastMessage
        identifier: broadcast_id
        attributes: [member_id, published_seq, body, kind, sent_at]
        references:
          - { entity: FanReply, owned_by: ReplyIntake, relationship: 반응은 답장 하나에 대한 것 }
          - { entity: BroadcastRun, owned_by: Broadcast, relationship: 메시지는 생성 한 번에서 나온다 }
      - name: BroadcastRun
        identifier: run_id
        attributes: [member_id, published_seq, status, stage_ms, blocked_count, tokens, error, started_at]
        references:
          - { entity: FanReply, owned_by: ReplyIntake, relationship: 생성 한 번은 답장 하나에 대한 것 }

  - name: Server
    summary: HTTP 접수와 SSE 전송 (신규)
    behaviour: >
      POST로 답장을 받고, GET 스트림으로 모두에게 같은 이벤트를 보낸다. 이벤트 id는 broadcast_id이며,
      Last-Event-ID로 다시 붙으면 그 뒤만 DB에서 다시 보낸다. 1:1 대화 경로는 없다.
      공개 시점 published_seq는 서버 설정값이며 사람이 바꾼다.
    responsibilities:
      - 전송 계층
    depends_on:
      - { component: ReplyIntake, interaction: 답장 접수, style: sync }
      - { component: Broadcast, interaction: 이벤트 구독, style: event }
    dependents: []
    entities: []

  - name: Evaluation
    summary: 시나리오 실행, 판정, 지표표 (기존 run_eval.py 확장)
    behaviour: >
      누설은 Guard의 코드 대조로 판정한다. 판정 모델(생성과 다른 모델)에는 숨은 사실을 주지 않고,
      응답과 공개 정본만 보고 거절·암시, 모순, 말투를 판정한다. 누설과 정본 위반은 게이트, 말투 점수는 참고 지표다.
      판정 응답을 읽지 못하면 통과가 아니라 미판정이다. 모델, 임베딩, 검색 방식, 커밋을 결과에 저장한다.
    responsibilities:
      - 평가 실행과 기록
    depends_on:
      - { component: Broadcast, interaction: 반응 생성, style: async }
      - { component: Retrieval, interaction: 방식 비교, style: async }
      - { component: Backends, interaction: 판정, style: async }
      - { component: CanonCore, interaction: 시나리오의 정본, style: sync }
      - { component: Guard, interaction: 누설과 정본 위반 판정, style: async }
    dependents: []
    entities:
      - { name: EvalRun, identifier: run_id, attributes: [started_at, hypothesis, config, spec_version] }
      - { name: EvalResult, identifier: run_id_case_id_metric, attributes: [case_id, metric, value, output] }

  - name: ProductionAgent
    summary: 2단계(집착) 콘티 초안과 정본 위반 검사 (신규, LangGraph)
    behaviour: >
      프롬프트에 넣는 정본은 허용 목록 셋뿐이다: (1) layer가 canon이고 reveal_after_seq가 있는 사실의 문장,
      (2) 멤버 엔티티의 name, (3) 1·2단계의 name. 아직 공개 전인 편의 사실은 쓸 수 있다.
      다른 엔티티의 이름·별칭·attrs, 단계 요약, 결정 로그, 제작 전용 사실, production_only, production_note는 넣지 않는다. 숨은 사실 대조는 초안을 받은 뒤 코드가 한다.
      초안 → 검사 → 재작성 루프는 상한 2회이며, 재작성에는 걸린 핵심어를 주지 않는다. 결과는 파일로 남기고 팬에게 보내지 않는다.
    responsibilities:
      - 콘티 초안
    depends_on:
      - { component: CanonCore, interaction: 비밀이 아닌 정본, style: sync }
      - { component: Backends, interaction: 초안 생성, style: async }
      - { component: Guard, interaction: 정본 위반 검사, style: async }
    dependents: []
    external_dependencies:
      - { name: LangGraph, kind: other, purpose: 재작성 루프 }
    entities: []
```

## 구조도

```mermaid
flowchart LR
  Server -->|답장 접수| ReplyIntake
  Server -->|이벤트 구독| Broadcast
  Broadcast -->|선택된 답장| ReplyIntake
  Broadcast -->|사실 검색| Retrieval
  Broadcast -->|회상·저장| Memory
  Broadcast -->|카드| Persona
  Broadcast -->|생성| Backends
  Broadcast -->|검사| Guard
  Broadcast -->|공개 상태| CanonCore
  ReplyIntake -->|최종 선택| Backends
  Persona --> CanonCore
  Persona --> WorldState
  Retrieval --> CanonCore
  Retrieval --> Embedding
  Memory --> Embedding
  Memory --> Backends
  Memory --> WorldState
  Guard --> CanonCore
  Guard --> Embedding
  CanonCore --> Embedding
  Guard --> Backends
  Memory --> Guard
  Evaluation --> Guard
  Evaluation --> Broadcast
  Evaluation --> Retrieval
  Evaluation --> Backends
  Evaluation --> CanonCore
  ProductionAgent --> CanonCore
  ProductionAgent --> Backends
  ProductionAgent --> Guard
```

텍스트 대체: 방송 경로는 Server → ReplyIntake·Broadcast이고, Broadcast가 검색, 기억, 카드, 생성, 검사를 부른다. 적재(CanonCore의 `ingest.py`), Evaluation, ProductionAgent는 방송과 따로 실행한다. 화살표는 호출 방향이며 순환은 없다.

## 방송 한 번의 흐름과 단계 사이 인터페이스

| 순서 | 단계 | 받는 것 | 넘기는 것 | 실패하면 |
|---|---|---|---|---|
| 1 | 접수 (ReplyIntake) | fan_id, member_id, 본문 | 저장된 답장, 위기면 안내 문구 | 길이 초과는 거절 |
| 2 | 선택 (ReplyIntake) | 10초 또는 30개 묶음 (가정) | 답장 최대 3개 | 규칙 상위로 대체 |
| 3 | 검색·회상 (Retrieval, Memory, 병렬). 3~8은 답장 하나씩 | member_id, published_seq, 답장, fan_id | 사실 목록, 기억 목록 | 사실 없이 "세계 이야기 하지 않기" 카드 |
| 4 | 조립 (Persona) | 사실, 기억, 명세 | system, prompt | 방송 중단, 기록 |
| 5 | 생성 (Backends) | system, prompt | 텍스트 조각 | 제한 시간 후 중단, 기록 |
| 6 | 분할·검사 (Broadcast, Guard) | 조각 | 통과한 메시지 | 차단, 조건부 1회 재생성 |
| 7 | 전송 (Server) | 저장된 메시지 | SSE 이벤트 | 재접속 시 다시 보냄 |
| 8 | 사후 처리 (Memory, Broadcast) | 보낸 메시지, 반응한 답장과 fan_id | 멤버 기억, 팬 기억, claim, BroadcastRun | 기록만 |

메서드 서명과 자료형은 Contract Design에서 정한다.

## 컴포넌트 요약

| 컴포넌트 | 모듈 | 상태 | bolt | 의존 |
|---|---|---|---|---|
| CanonCore | `canon.py`, `ingest.py` | 확장 | 2 | Embedding |
| WorldState | `world.py` | 확장 | 3 | 없음 |
| Backends | `llm.py` | 유지 (사용량 추가) | 4 | 없음 |
| Embedding | `embeddings.py` | 신규 | 2 | 없음 |
| Retrieval | `retrieval.py` | 신규 (사람 작성) | 2 | CanonCore, Embedding |
| Persona | `persona.py` | 사실 공급원만 교체 | 2 | CanonCore, WorldState |
| Guard | `guard.py`, `checks.py` | 분리 (게이트는 사람 작성) | 5 | CanonCore, Embedding, Backends |
| Memory | `memory.py` | 신규 | 3 | Embedding, Backends, WorldState, Guard |
| ReplyIntake | `replies.py` | 신규 | 5 | Backends |
| Broadcast | `broadcast.py` | 확장 (분할은 사람 코드) | 5 | ReplyIntake, Retrieval, Memory, Persona, Backends, Guard, CanonCore |
| Server | `server.py` | 신규 | 5 | ReplyIntake, Broadcast |
| Evaluation | `scripts/run_eval.py` | 확장 | 4, 7 | Broadcast, Retrieval, Backends, CanonCore, Guard |
| ProductionAgent | `production.py` | 신규 | 6 | CanonCore, Backends, Guard |

Memory(bolt 3)가 쓰는 Guard의 저장 전 검사는 bolt 3에서는 지금의 `spoiler_hits`를 옮겨 쓰고, bolt 5에서 네 가지 검사로 넓힌다.

## 데이터 소유

| 데이터 | 소유 | 비고 |
|---|---|---|
| Stage, Episode, CanonEntity, Fact, CreativeDecision, PersonaSpec, Chunk | CanonCore | `facts.fact_key`(UNIQUE), `chunks.embed_model` 추가. 쓰기는 `ingest.py`만, Retrieval은 읽기만 |
| WorldClock, MemberState, MemberEvent, WorldContradiction | WorldState | `world_contradictions` 테이블 추가 |
| Fan, FanReply | ReplyIntake | `fan_id`는 브라우저가 만든 UUID, 계정 없음 |
| FanMemory, MemberMemory | Memory | `member_memories` 테이블 추가 |
| BroadcastMessage, BroadcastRun | Broadcast | `broadcasts`, 신규 `broadcast_runs` |
| EvalRun, EvalResult | Evaluation | 그대로 |

`publish_state` 뷰와 `episodes.published_at`은 쓰지 않고 공개 시점은 설정값으로 넘긴다. `clue_drops` 테이블과 멤버 끼어들기(`interjection`)는 이번 요구사항에 없어 만들지 않는다.

## 분리 근거

| 컴포넌트 | 따로 두는 이유 |
|---|---|
| CanonCore, Persona, WorldState | 이미 있고 테스트가 지킨다 |
| Backends, Embedding | 외부 모델 교체 지점 |
| Retrieval | 누설 규칙이 SQL로 모이는 곳, 사람이 쓴다 |
| Guard | 게이트를 한곳에서 보고 시험한다 |
| Memory | 팬 데이터 격리 규칙이 따로 있다 |
| ReplyIntake | 위드 입력이 들어오는 신뢰 경계 |
| Broadcast, Server | 파이프라인과 전송을 나눠 서버 없이 평가한다 |
| Evaluation | 방송 코드를 밖에서 잰다 |
| ProductionAgent | 방송과 실행 흐름(LangGraph 루프)이 다르다 |
