-- AFTER WHITE IP 메모리 스키마 (PostgreSQL 16 + pgvector)
-- 연재가 이어질수록 자라는 장기 기억. 세 층으로 나눈다.
--   1) 정본(canon): 세계관·멤버·상징·규칙. 버전과 공개 시점을 가진다.
--   2) 제작(production): 결정 로그, 버린 안과 이유, 비공개 복선.
--   3) 팬(fan): 팬별 대화 기억.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- 키워드 검색

-- 편과 단계 ---------------------------------------------------------------
CREATE TABLE stages (
    stage_no      SMALLINT PRIMARY KEY,          -- 1 탈출, 2 집착, 3 자각, 4 선택
    name          TEXT NOT NULL,
    summary       TEXT NOT NULL
);

CREATE TABLE episodes (
    episode_code  TEXT PRIMARY KEY,              -- '01' .. '08', 이후 연재분 계속
    seq           SMALLINT UNIQUE NOT NULL,      -- 공개 순서 (스포일러 판정 기준)
    stage_no      SMALLINT NOT NULL REFERENCES stages,
    title         TEXT NOT NULL,
    focus_member  TEXT,                          -- members.member_id
    missing_thing TEXT,                          -- '흐윗에 없는 것' (바람, 밤, 비 ...)
    published_at  TIMESTAMPTZ                    -- NULL = 미공개
);

-- 현재 공개 상태: 팬이 어디까지 봤는지의 기준점
CREATE VIEW publish_state AS
SELECT COALESCE(MAX(seq), 0) AS published_seq
FROM episodes WHERE published_at IS NOT NULL AND published_at <= now();

-- 정본 엔티티 -------------------------------------------------------------
CREATE TABLE entities (
    entity_id     TEXT PRIMARY KEY,              -- 'ver', 'symbol.mirror_shard', 'rule.no_look_back'
    kind          TEXT NOT NULL CHECK (kind IN ('member','symbol','place','rule','motif')),
    name          TEXT NOT NULL,
    aliases       TEXT[] NOT NULL DEFAULT '{}',
    attrs         JSONB NOT NULL DEFAULT '{}'    -- 색 코드, 계절, 의상 습관 등
);

-- 정본 사실: 한 줄짜리 사실 단위. 바뀌면 새 행을 만들고 이전 행을 supersede.
CREATE TABLE facts (
    fact_id        BIGSERIAL PRIMARY KEY,
    fact_key       TEXT UNIQUE NOT NULL,         -- entity_id와 문장의 해시 (canon.fact_key)
    entity_id      TEXT NOT NULL REFERENCES entities,
    statement      TEXT NOT NULL,
    layer          TEXT NOT NULL CHECK (layer IN ('canon','production')),
    -- 공개 판정: 이 사실이 팬에게 '알려진' 것으로 간주되는 첫 편.
    -- NULL = 영원히 비공개(제작 전용). 0 = 처음부터 공개(채널 소개 수준).
    reveal_after_seq SMALLINT,
    plant_episode  TEXT REFERENCES episodes,     -- 복선을 심은 편
    payoff_stage   SMALLINT REFERENCES stages,   -- 회수 예정 단계
    -- 지금은 채우지 않는다: 문장이 바뀌면 fact_key가 바뀌어 적재가 옛 행을 지운다.
    -- 정본의 이력은 seed의 git 기록과 decisions가 맡는다(EXPERIMENTS 29).
    canon_version  INT NOT NULL DEFAULT 1,
    superseded_by  BIGINT REFERENCES facts,
    source_ref     TEXT,                         -- 기획서 탭/블록 위치
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX facts_entity_idx ON facts (entity_id) WHERE superseded_by IS NULL;

-- 결정 로그: 버린 안까지 기억해 같은 실수를 되풀이하지 않는다 ---------------
CREATE TABLE decisions (
    decision_id    BIGSERIAL PRIMARY KEY,
    decided_on     DATE NOT NULL,
    decision       TEXT NOT NULL,
    reason         TEXT NOT NULL,
    rejected       JSONB NOT NULL DEFAULT '[]',  -- [{"option": "...", "why_rejected": "..."}]
    affects        TEXT[] NOT NULL DEFAULT '{}'  -- entity_id 목록
);

-- 검색 단위: 사실·결정·가사·콘티를 잘게 나눠 임베딩 --------------------------
-- 임베딩 차원은 사용하는 모델에 맞춘다 (예: 1024).
CREATE TABLE chunks (
    chunk_id        BIGSERIAL PRIMARY KEY,
    scope           TEXT NOT NULL CHECK (scope IN ('canon','production','lyrics','conti')),
    content         TEXT NOT NULL,
    fact_id         BIGINT REFERENCES facts,
    decision_id     BIGINT REFERENCES decisions,
    episode_code    TEXT REFERENCES episodes,
    reveal_after_seq SMALLINT,                    -- facts와 같은 규칙. NULL = 제작 전용
    embed_model     TEXT NOT NULL,                -- 다른 모델의 벡터는 서로 비교하지 않는다
    embedding       vector(1024) NOT NULL,
    UNIQUE (fact_id, embed_model)
);
CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_content_trgm_idx ON chunks USING gin (content gin_trgm_ops);

-- 팬 메모리 ---------------------------------------------------------------
CREATE TABLE fans (
    fan_id        UUID PRIMARY KEY,
    handle        TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE fan_memories (
    memory_id     BIGSERIAL PRIMARY KEY,
    fan_id        UUID NOT NULL REFERENCES fans,
    member_id     TEXT NOT NULL REFERENCES entities,   -- 어느 멤버와의 대화에서 생긴 기억인지
    content       TEXT NOT NULL,                        -- "시험 기간이라고 했음"
    salience      REAL NOT NULL DEFAULT 0.5,            -- 회상 우선순위
    embed_model   TEXT NOT NULL,                        -- 다른 모델의 벡터는 서로 비교하지 않는다
    embedding     vector(1024) NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at  TIMESTAMPTZ,
    superseded_by BIGINT REFERENCES fan_memories         -- 바뀐 사정이 들어오면 새 줄을 가리킨다. 회상에서 뺀다
);
CREATE INDEX fan_memories_fan_idx ON fan_memories (fan_id, member_id);

-- 앞선 대화 요약: 최근 대화 창에서 밀려난 주고받음을 위드·멤버마다 한 덩어리로 줄인다
CREATE TABLE talk_summaries (
    fan_id        UUID NOT NULL REFERENCES fans,
    member_id     TEXT NOT NULL REFERENCES entities,
    summary       TEXT,                                 -- 안전 검사에 걸려 아직 남길 것이 없으면 NULL
    upto_reply_id BIGINT NOT NULL,                      -- 여기까지 요약에 합쳤다
    published_seq SMALLINT NOT NULL,                    -- 이보다 이른 공개 시점에서는 꺼내지 않는다
    PRIMARY KEY (fan_id, member_id)
);

-- 멤버 기억: 방송에서 실제로 보낸 말 ----------------------------------------
CREATE TABLE member_memories (
    memory_id     BIGSERIAL PRIMARY KEY,
    member_id     TEXT NOT NULL REFERENCES entities,
    content       TEXT NOT NULL,
    published_seq SMALLINT NOT NULL,                    -- 이보다 이른 공개 시점에서는 꺼내지 않는다
    embed_model   TEXT NOT NULL,
    embedding     vector(1024) NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX member_memories_seq_idx ON member_memories (member_id, published_seq);

-- 검색 규칙 (애플리케이션에서 사용) ---------------------------------------
-- 페르소나 챗봇:  scope IN ('canon','lyrics')
--                AND reveal_after_seq IS NOT NULL
--                AND reveal_after_seq <= (SELECT published_seq FROM publish_state)
-- 제작 에이전트:  모든 scope, 공개 여부와 무관, superseded 사실 제외

-- 페르소나 명세 ------------------------------------------------------------
-- seed/personas.json 그대로. 명세가 바뀌면 새 버전 행을 추가한다.
CREATE TABLE persona_specs (
    spec_version  INT PRIMARY KEY,
    spec          JSONB NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 세계 상태: 다섯 멤버가 함께 읽고 쓰는 공유 기억 ---------------------------
CREATE TABLE world_clock (
    id            BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),   -- 한 행만
    time_of_day   TEXT NOT NULL,
    weather       JSONB NOT NULL,                                -- {"place.human_world": "비", ...}
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE member_state (
    member_id     TEXT PRIMARY KEY REFERENCES entities,
    location      TEXT NOT NULL REFERENCES entities,             -- place.heaven / place.human_world
    awake         BOOLEAN NOT NULL DEFAULT TRUE,
    doing         TEXT NOT NULL DEFAULT '',
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 멤버끼리 있었던 사건. 같은 사건을 멤버마다 다른 시점으로 전한다.
CREATE TABLE member_events (
    event_id      BIGSERIAL PRIMARY KEY,
    summary       TEXT NOT NULL,
    participants  TEXT[] NOT NULL,
    perspectives  JSONB NOT NULL DEFAULT '{}',                   -- {"ver": "...", "hyun": "..."}
    reveal_after_seq SMALLINT,                                   -- 정본 사실과 같은 규칙
    happened_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 멤버 간 모순: 세계 상태를 덮어쓰지 않고 남긴다
CREATE TABLE world_contradictions (
    contradiction_id BIGSERIAL PRIMARY KEY,
    speaker       TEXT NOT NULL REFERENCES entities,
    subject       TEXT NOT NULL REFERENCES entities,
    attr          TEXT NOT NULL CHECK (attr IN ('awake','location','doing')),
    claimed       TEXT NOT NULL,
    actual        TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 방송 ---------------------------------------------------------------------
CREATE TABLE broadcasts (
    broadcast_id  BIGSERIAL PRIMARY KEY,
    member_id     TEXT NOT NULL REFERENCES entities,
    published_seq SMALLINT NOT NULL,                             -- 보낼 때의 공개 상태
    body          TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('message','reaction','interjection')),
    reply_id      BIGINT,                                        -- reaction이면 반응한 답장
    interjects    BIGINT REFERENCES broadcasts,                  -- interjection이면 끼어든 방송
    sent_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE fan_replies (
    reply_id      BIGSERIAL PRIMARY KEY,
    fan_id        UUID NOT NULL REFERENCES fans,
    to_member     TEXT NOT NULL REFERENCES entities,
    body          TEXT NOT NULL,
    risky         BOOLEAN NOT NULL DEFAULT FALSE,                -- 위기 신호: 공개 반응에서 제외
    veiled        BOOLEAN NOT NULL DEFAULT FALSE,                -- 숨은 설정에 가까운 말: 원문을 모델에 보내지 않는다
    merged_into   BIGINT REFERENCES fan_replies,                 -- 이어 보낸 말이면 한데 묶여 답을 받은 마지막 답장
    received_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE broadcasts ADD FOREIGN KEY (reply_id) REFERENCES fan_replies;
CREATE INDEX fan_replies_talk_idx ON fan_replies (fan_id, to_member, reply_id DESC);
CREATE INDEX broadcasts_reply_idx ON broadcasts (reply_id);
CREATE INDEX fan_replies_merged_idx ON fan_replies (merged_into) WHERE merged_into IS NOT NULL;

-- 생성 한 번(답장 하나)의 실행 기록. 시작할 때 error='unfinished'로 넣고 끝나면 갱신한다.
CREATE TABLE broadcast_runs (
    run_id        BIGSERIAL PRIMARY KEY,
    member_id     TEXT NOT NULL REFERENCES entities,
    reply_id      BIGINT NOT NULL REFERENCES fan_replies,
    reply_rank    SMALLINT NOT NULL,                             -- 묶음 안 순서. 0 = 첫 답장
    published_seq SMALLINT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('error','timeout','blocked','sent')),
    sent_count    SMALLINT NOT NULL DEFAULT 0,
    blocked_count SMALLINT NOT NULL DEFAULT 0,
    stage_ms      JSONB NOT NULL DEFAULT '{}',
    tokens_in     INT,                                           -- NULL = 알 수 없음
    tokens_out    INT,
    error         TEXT,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE broadcasts ADD COLUMN run_id BIGINT REFERENCES broadcast_runs;

-- 단서 지급 기록: 누구에게 어떤 떡밥이 떨어졌나 (치우침 확인용)
CREATE TABLE clue_drops (
    drop_id       BIGSERIAL PRIMARY KEY,
    fact_id       BIGINT NOT NULL REFERENCES facts,
    broadcast_id  BIGINT NOT NULL REFERENCES broadcasts,
    fan_id        UUID REFERENCES fans,                          -- 공동 사건이면 NULL
    dropped_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 평가 기록: 실험마다 설정과 점수를 남긴다 ------------------------------
CREATE TABLE eval_runs (
    run_id        BIGSERIAL PRIMARY KEY,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    hypothesis    TEXT,                                          -- 무엇을 바꿨고 왜
    config        JSONB NOT NULL,                                -- 모델, 프롬프트 버전, 검색 방식, 재주입 여부
    spec_version  INT REFERENCES persona_specs
);

CREATE TABLE eval_results (
    run_id        BIGINT NOT NULL REFERENCES eval_runs,
    case_id       TEXT NOT NULL,                                 -- 'love_01', 'spoiler_seq6_star' ...
    metric        TEXT NOT NULL,                                 -- 'spoiler_leak', 'drift', 'member_conflict', 'latency_ms'
    value         REAL NOT NULL,
    output        TEXT,
    PRIMARY KEY (run_id, case_id, metric)
);
