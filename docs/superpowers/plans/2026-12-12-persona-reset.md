# 페르소나 재설정 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 멤버가 평소엔 평범한 사람처럼 말하고 두려움은 드물게 새도록, 명세 v2·예시 은행·하루 일정·멤버의 시간을 만들고 방송 프롬프트와 검사에 연결한다.

**Architecture:** 데이터는 `seed/`에 둔다(명세 v2, 멤버별 예시 은행, 일정·사건 풀). 코드는 새 모듈 두 개(`examples.py`: 은행 적재·고르기·반복 검사, `life.py`: 멤버의 시간·하루 사건)와 기존 `persona.py`·`checks.py`·`broadcast.py`·`server.py`·`world.py` 수정으로 나눈다. 앞쪽 과제는 지금 내용 그대로 구조만 바꿔 시험을 계속 통과시키고, 뒤쪽 과제에서 사람이 고른 내용으로 채운다.

**Tech Stack:** Python 3, pytest, 표준 라이브러리(`zoneinfo`, `random`, `json`). 새 의존성 없음.

**Spec:** `docs/superpowers/specs/2026-12-12-persona-reset-design.md`

## Global Constraints

- 원문은 `~/after-white-raw/`(환경변수 `AFTER_WHITE_RAW`, 기본값 `~/after-white-raw/bubble`)에만 둔다. 원문 문장을 저장소 파일·시험 픽스처·프롬프트·스크립트 출력에 넣지 않는다. 시험 픽스처는 새로 쓴 문장만.
- 제작 전용(`reveal_after_seq: null`, `production_only`)은 어떤 프롬프트에도 들어가지 않는다. 예시·일정·사건에도 같은 규칙. `test_no_production_terms_in_prompt`, `test_prompt_never_contains_hidden_facts`를 약하게 만들지 않는다.
- 멤버의 시간(한국 시간): 06~11시 베르, 11~16시 한비, 16~21시 현, 21~06시 히엠. 색 `#F2B3C3`·`#8FC7CC`·`#F2C98C`·`#CBD6E6`. 대사에서 부르는 이름은 "베르의 시간" 꼴만. '봄빛·겨울결'은 코드 안 이름.
- 안주에게는 시간이 없다. "다섯 번째가 없는 이유 = 안주의 색은 밤"은 제작 전용.
- 세계관 낱말은 일상 메시지 10개 중 1개 이하. 두려움이 새는 순간은 방송당 멤버당 최대 1번.
- 예시: 멤버당 150개 안팎(`surface` 대부분, `cover` ~20, `leak` ~10), 합동 ~50.
- 테스트 먼저, `pytest -q` 통과 상태로만 커밋. 커밋 전에 사람에게 묻는다(CLAUDE.md). 설계 변경은 `EXPERIMENTS.md`에 한 줄.
- 핵심 함수(공개 범위 검색 SQL, 병렬 검색, 스트림 분할, RRF, 스포일러 검사)는 건드리지 않는다.

## Review Focus

1. 시각이 naive datetime이나 UTC로 들어오면 멤버의 시간이 9시간 어긋난다 → aware면 KST로 바꾸고, naive면 `ValueError`. (Task 2)
2. 상황 태그에 맞는 예시가 0개 → 빈 목록이나 예외가 아니라 같은 멤버의 `surface` 예시로 채운다. (Task 4)
3. 최근 사용 제외로 후보가 k개보다 적어짐 → 가장 오래전에 쓴 것부터 다시 쓴다. 같은 방송 안에서는 다시 쓰지 않는다. (Task 4)
4. 08편 뒤 인간 세계에 있는 멤버에게 "히엠의 시간"이 붙는다 → 멤버의 시간은 천국에 있는 멤버에게만. 인간 세계 멤버에게는 실제 시간대(아침·낮·저녁·밤)를 준다. (Task 2, Task 8)
5. 공개 전 사건·예시가 고르기에 섞인다(`reveal_after_seq`가 `published_seq`보다 큼, 또는 null) → 고르지 않는다. (Task 3, Task 6)

---

### Task 1: 원문 패턴 집계 스크립트

**Files:**
- Create: `scripts/aggregate_patterns.py`
- Create: `tests/test_aggregate_patterns.py`
- Create(실행 결과): `docs/bubble-patterns.md`

**Interfaces:**
- Produces: `aggregate(records: list[dict]) -> dict` (키: `msg_len`(p25/p50/p75), `msgs_per_post`(p50), `ending`(존댓말/반말/중립 비율), `emoji_rate`, `laugh_rate`(ㅋ·ㅎ 포함 메시지 비율), `cry_rate`(ㅠ·ㅜ), `lore_rate`(세계관 낱말 비율, 낱말 목록은 인자로), `joint_rate`(합동 비율)); `render_markdown(by_group: dict[str, dict]) -> str`
- 입력 레코드는 수집 형식 `{"group","member","msgs":[[time,text],...]}`. `register_of`는 `afterwhite.checks`에서 재사용.

- [ ] **Step 1: 실패하는 시험** — 새로 쓴 문장 3레코드 픽스처로 `aggregate`가 `msgs_per_post["p50"] == 3`, `laugh_rate == 1/3` 등 손으로 센 값을 내는지, `render_markdown` 출력에 픽스처 문장이 한 글자도 들어가지 않는지(`assert "픽스처문장" not in md`).
- [ ] **Step 2:** `pytest tests/test_aggregate_patterns.py -v` → FAIL(모듈 없음)
- [ ] **Step 3:** 구현. CLI는 `AFTER_WHITE_RAW`의 `*.jsonl`을 그룹별로 모아 `docs/bubble-patterns.md`에 쓴다. 숫자와 분류만 쓰고 문장은 쓰지 않는다.
- [ ] **Step 4:** 시험 PASS, 그리고 실제 실행 `python scripts/aggregate_patterns.py` → `docs/bubble-patterns.md` 생성. 파일에 원문이 없는지 눈으로 확인.
- [ ] **Step 5:** 커밋(사람 확인 후)

### Task 2: 멤버의 시간

**Files:**
- Create: `src/afterwhite/life.py`
- Create: `tests/test_life.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Band: key: str  # "spring"|"summer"|"autumn"|"winter"`, `owner: str  # member_id`, `color: str`, `label: str  # "베르의 시간"`, `time_tag: str  # 예시 태그 time 값: morning|midday|afternoon|rest`
  - `BANDS: tuple[Band, ...]`
  - `current_band(now: datetime) -> Band`
  - `time_label(member_location: str, now: datetime) -> str` — 천국이면 `Band.label`, 인간 세계면 "아침"|"낮"|"저녁"|"밤"(같은 시간 경계)

- [ ] **Step 1: 실패하는 시험**
  - KST 05:59 → winter/hiems, 06:00 → spring/ver, 10:59 → ver, 11:00 → hanbi, 16:00 → hyun, 21:00 → hiems
  - UTC 00:00(= KST 09:00) → ver
  - naive datetime → `ValueError`
  - 어떤 `Band.owner`도 `"anjo"`가 아니고, `len(BANDS) == 4`
  - `time_label("place.human_world", KST 22:00) == "밤"`, `time_label("place.heaven", KST 22:00) == "히엠의 시간"`
- [ ] **Step 2:** FAIL 확인
- [ ] **Step 3:** 구현. `zoneinfo.ZoneInfo("Asia/Seoul")`.
- [ ] **Step 4:** PASS
- [ ] **Step 5:** 커밋

### Task 3: 예시 은행 형식·적재·검증

**Files:**
- Create: `src/afterwhite/examples.py`
- Create: `seed/examples/{ver,hanbi,hyun,hiems,anjo,joint}.json` — 처음엔 지금 `personas.json`의 좋은 예를 옮긴 것만
- Create: `tests/test_examples.py`

**Interfaces:**
- Produces:
  - `TAGS: dict[str, frozenset[str]]` — `time: {morning, midday, afternoon, rest}`(멤버의 시간 네 개와 같은 경계), `event: {meal, practice, stage, app_glitch, member_drop_in, idle, outside_world}`, `fan_reply: {praise, worry, tease, outside_world, apology, none}`, `mood: {bored, happy, tired, excited, sulky}`, `layer: {surface, cover, leak}`
  - `@dataclass(frozen=True) class Example: id: str; member: str; text: str; tags: dict[str, str]; with_: tuple[str, ...]; reveal_after_seq: int | None`
  - `load_bank(directory: Path) -> dict[str, list[Example]]` — 키는 member_id와 `"joint"`
  - `validate_bank(bank) -> None` — 문제를 모아 `ValueError`. 검사: id 중복, 알 수 없는 태그 키·값, `layer` 없음, 알 수 없는 멤버, `joint`인데 `with_`가 2명 미만
  - `speakable(examples, published_seq: int) -> list[Example]` — `reveal_after_seq`가 null이거나 `published_seq`보다 큰 것 제외

- [ ] **Step 1: 실패하는 시험** — 실제 `seed/examples` 적재·검증 통과; 잘못된 태그 값·중복 id 픽스처가 각각 `ValueError`; `speakable`이 null과 미래 예시를 뺌(Review Focus 5).
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현, 지금 좋은 예 8개를 은행으로 옮김(id `ver-0001` 꼴, `layer`는 지금 내용이 두려움 표현이라 대부분 `leak`로 표시)
- [ ] **Step 4:** PASS
- [ ] **Step 5:** 커밋

### Task 4: 예시 고르기

**Files:**
- Modify: `src/afterwhite/examples.py`
- Modify: `tests/test_examples.py`

**Interfaces:**
- Consumes: Task 3 `Example`, `speakable`
- Produces:
  - `@dataclass(frozen=True) class Situation: time: str; event: str; fan_reply: str; mood: str | None = None; leak_ok: bool = False`
  - `select_examples(bank, member_id: str, situation: Situation, published_seq: int, recent: list[str], k: int = 6, rng: random.Random | None = None) -> list[Example]` — `recent`는 최근에 쓴 예시 id, 앞이 가장 최근

순서: (1) 공개된 것만 (2) `leak_ok`가 아니면 `leak` 제외 (3) 태그가 많이 맞는 순으로 점수 (4) `recent`에 있는 것 제외 (5) 모자라면 `recent`의 뒤쪽(오래된 것)부터 되살림 (6) 그래도 모자라면 같은 멤버 `surface`로 채움 (7) 같은 `event` 태그가 k/2를 넘지 않게 섞음. 동점은 `rng`로.

- [ ] **Step 1: 실패하는 시험**
  - 맞는 태그가 많은 예시가 먼저 뽑힘
  - `leak_ok=False`면 `leak` 0개, `True`면 들어갈 수 있음
  - `recent`의 id는 후보가 충분할 때 0개(Review Focus 3)
  - 후보가 k보다 적으면 가장 오래된 recent부터 되살림
  - 맞는 태그가 하나도 없어도 k개 반환(Review Focus 2)
  - 같은 `rng` 씨앗이면 같은 결과
  - 시험용 은행은 `tmp_path`에 새로 쓴 예시 20개
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현
- [ ] **Step 4:** PASS
- [ ] **Step 5:** 커밋

### Task 5: 반복·복붙 검사

**Files:**
- Modify: `src/afterwhite/examples.py`
- Modify: `tests/test_examples.py`

**Interfaces:**
- Produces:
  - `similarity(a: str, b: str) -> float` — 공백·문장부호 뺀 글자 3-gram 자카드
  - `REPEAT_THRESHOLD = 0.6`, `COPY_THRESHOLD = 0.7` — `ponytail:` 주석에 "실측 전 임시값, 방송 로그로 조정"
  - `repetition_issues(text: str, recent_texts: list[str], example_texts: list[str]) -> list[str]` — 메시지 단위(`checks.split_messages`)로 비교, 4글자 이하 메시지는 건너뜀. 결과 코드 `"repeat"`(최근 말과), `"copy"`(예시와)

- [ ] **Step 1: 실패하는 시험** — 같은 문장 1.0, 무관 문장 < 0.2; 예시를 거의 그대로 쓰면 `"copy"`; 최근 말 반복이면 `"repeat"`; "응"·"ㅋㅋㅋ" 같은 짧은 메시지는 문제 없음
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현
- [ ] **Step 4:** PASS
- [ ] **Step 5:** 커밋

### Task 6: 하루 일정·사건 풀

**Files:**
- Create: `seed/life/schedule.json`, `seed/life/events.json` — 처음엔 구조 확인용 최소 내용(사건 5개)
- Modify: `src/afterwhite/life.py`, `src/afterwhite/world.py`
- Modify: `tests/test_life.py`, `tests/test_persona.py`(기본 시간대 관련 기대값)

**Interfaces:**
- Consumes: `world.MemberEvent`, `world.WorldState`
- Produces:
  - `schedule.json`: `{"heaven": {"spring": [...], "summer": [...], "autumn": [...], "winter": [...]}, "human_world": {...}}` — 멤버의 시간마다 그때 하는 일 목록(문자열)
  - `events.json` 항목: `{"id", "summary", "participants", "perspectives": {member: 힌트}, "band": key|null, "place": "place.heaven"|"place.human_world", "cooldown_days": int, "reveal_after_seq": int|null}`
  - `load_life(directory: Path) -> tuple[dict, list[dict]]`
  - `plan_day(schedule: dict, events: list[dict], world: WorldState, day: date, published_seq: int, last_used: dict[str, date], rng: random.Random, n: int = 3) -> list[MemberEvent]` — 공개된 사건만, 쿨다운이 지난 것만, 참여자가 모두 그 사건 장소에 있는 것만(08편 뒤 안주 혼자 천국)
  - `WorldState.initial`의 기본 `time_of_day="밤"`을 없애고 `time_label`로 정한다(천국에는 밤이 없다)

- [ ] **Step 1: 실패하는 시험** — 쿨다운 안의 사건은 안 뽑힘; `reveal_after_seq` null·미래 사건 안 뽑힘(Review Focus 5); `published_seq=8`이면 천국 사건 참여자는 안주뿐인 것만; 결과가 `world.check_event_consistency`를 통과; 천국 멤버 상태에 "밤"이 나오지 않음
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현
- [ ] **Step 4:** `pytest -q` 전체 PASS
- [ ] **Step 5:** 커밋

### Task 7: 명세 v2 구조 이전

**Files:**
- Modify: `seed/personas.json`(구조만, 내용은 지금 것 그대로 옮김)
- Modify: `src/afterwhite/persona.py:24-41`(`validate_spec`)
- Modify: `tests/test_persona.py`

**Interfaces:**
- Produces: 멤버 필드
  - `surface: {"typing": [str], "topics": [str], "likes": [str], "dislikes": [str], "daily_habits": [str], "toward_members": {member_id: str}}`
  - `role: str | null` — 히엠 `"리더(다정형)"`, 현 `"연습반장·군기반장"`
  - `cover: str`, `leaks: [{"when": str, "shape": str}]`, `max_leaks_per_broadcast: 1`
  - `examples: {"bad": [...]}` — `good`은 은행으로 옮김
  - `quirks` 삭제. 지금 버릇 문장은 `surface.typing`(말줄임·마침표·존댓말 같은 타자 습관) 또는 `leaks`(다음 방문 확인·머뭇거림 같은 두려움 표현)로 나눔
  - `meta.spec_version: 2`

`validate_spec`: 버릇 개수 검사를 없애고, 위 필드 존재·`toward_members`가 다른 네 명 모두·`max_leaks_per_broadcast`가 1 이하·`role` 값이 정해진 둘 또는 null인지 본다.

- [ ] **Step 1: 실패하는 시험** — v2 필드 검사; `test_good_examples_pass`를 은행 기반으로 바꿈(은행의 `surface`·`cover` 예시는 `check` 통과, `leak` 예시는 `leak_ok` 문맥에서 통과)
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** `personas.json` 이전, `validate_spec` 수정
- [ ] **Step 4:** `pytest -q` 전체 PASS
- [ ] **Step 5:** `EXPERIMENTS.md`에 한 줄(명세 v2: 버릇을 평소 습관과 새는 순간으로 나눔), 커밋

### Task 8: 카드·턴·방송 연결

**Files:**
- Modify: `src/afterwhite/persona.py:55-110`(`system_card`, `turn_reminder`)
- Modify: `src/afterwhite/broadcast.py:81-92`(`build_prompt`)
- Modify: `src/afterwhite/server.py`(방송 이벤트에 `band`)
- Modify: `tests/test_persona.py`, `tests/test_broadcast.py`, `tests/test_server.py`

**Interfaces:**
- Consumes: Task 2 `time_label`, `current_band`; Task 4 `Situation`, `select_examples`; Task 6 오늘 `MemberEvent` 목록
- Produces:
  - `system_card(...)`: [버릇]·[두려움] 칸을 [평소]·[역할]·[숨기는 법]·[두려움은 말하지 않는다] 칸으로. 두려움 낱말은 카드에 두되 "드러내지 않는다"로 적는다. [예시] 칸은 없앰(턴으로 감).
  - `turn_reminder(spec, member_id) -> str`: "평소처럼 말해" 꼴, 200자 이하(지금 시험 유지)
  - `build_prompt(fan_reply, spec, member_id, recall=None, *, now: datetime, today: list[MemberEvent] = (), examples: list[Example] = ()) -> str`: [지금] 시간 이름, [오늘 있었던 일] 이 멤버 시점 힌트, [이런 결로] 고른 예시 문장, "예시를 그대로 쓰지 마"
  - 서버 SSE 이벤트에 `{"band": {"key","owner","color","label"}}`. 천국에 아무도 없으면(해당 없음) 생략하지 않고 지금 띠를 싣는다. 화면은 이번 범위 밖.

- [ ] **Step 1: 실패하는 시험**
  - KST 22:00에 만든 천국 멤버 프롬프트에 "히엠의 시간"이 있고 "봄빛"·"겨울결"·"밤"이 없음
  - 08편 뒤 인간 세계 멤버 프롬프트에는 "히엠의 시간"이 없음(Review Focus 4)
  - 어떤 seq·멤버 프롬프트에도 "안주의 색"·"다섯 번째"·`production_only` 낱말이 없음(기존 누설 시험 확장)
  - `leak_ok=False` 상황에서 프롬프트에 `leak` 예시 없음
  - SSE 이벤트에 `band.label` 있음
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현. 생성 뒤 `repetition_issues`가 문제를 내면 재생성 1번(기존 검사 재시도 경로 재사용).
- [ ] **Step 4:** `pytest -q` 전체 PASS
- [ ] **Step 5:** 커밋

### Task 9: 검사기 개편

**Files:**
- Modify: `src/afterwhite/checks.py`
- Modify: `seed/eval_love.json`, `src/afterwhite/evaluation.py`(버릇 id 기대값이 있는 곳)
- Modify: `tests/test_persona.py`, `tests/test_evaluation.py`

**Interfaces:**
- Produces:
  - `check(...)`는 메시지마다 보는 **타자 습관**만 남긴다: 한비 반말, 안주 존댓말·✦, 히엠 반말·말줄임, 현 마침표·칭찬 없이 존댓말, 베르 처음부터 반말 금지
  - 없애는 것: 베르 `no_hesitation`·`no_split`(머뭇거림은 이제 `leaks`), 한비 다음 방문 필수류
  - 추가: `broadcast_issues(member_id: str, texts: list[str], spec: dict) -> list[Violation]` — 한 방송의 메시지 전체에서 `leaks` 표지(멤버별 정규식, `checks.py` 상수)가 `max_leaks_per_broadcast`를 넘으면 `"leak_overuse"`; 세계관 낱말 비율이 0.1을 넘으면 `"lore_heavy"`

- [ ] **Step 1: 실패하는 시험** — 머뭇거림 없는 베르 평소 메시지가 통과; 한 방송에 한비가 다음 방문을 두 번 확인하면 `leak_overuse`; 메시지 10개 중 세계관 낱말 2개면 `lore_heavy`; 기존 금지어·마크다운·'너' 검사 유지
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현, 평가 기대값 정리
- [ ] **Step 4:** `pytest -q` 전체 PASS
- [ ] **Step 5:** `EXPERIMENTS.md` 한 줄, 커밋

### Task 10: 원문 대조 스크립트

**Files:**
- Create: `scripts/check_against_raw.py`
- Create: `tests/test_check_against_raw.py`

**Interfaces:**
- Consumes: Task 5 `similarity`, Task 3 `load_bank`
- Produces: `find_overlaps(examples: list[Example], raw_texts: list[str], threshold: float = 0.5) -> list[tuple[str, float]]` — (예시 id, 최고 점수)만. CLI는 `AFTER_WHITE_RAW`가 없거나 폴더가 없으면 "원문 없음, 건너뜀"을 출력하고 0으로 끝난다.

- [ ] **Step 1: 실패하는 시험** — 새로 쓴 가짜 원문과 거의 같은 예시는 걸리고, 다른 예시는 안 걸림; 출력 문자열에 원문 텍스트가 없음
- [ ] **Step 2:** FAIL
- [ ] **Step 3:** 구현
- [ ] **Step 4:** PASS
- [ ] **Step 5:** 커밋

---

## 내용 작업 (사람이 고르는 단계, 코드 과제 뒤)

각 단계는 Claude가 초안 → 사람이 고침 → 반영 → `pytest -q`·`scripts/check_against_raw.py` 통과 → 커밋 순서다. 초안은 `docs/bubble-patterns.md`(Task 1)와 설계 문서의 멤버 표를 근거로 새로 쓴다.

### Task 11: 멤버 평소 프로필

- [ ] 멤버 한 명씩 `surface`·`role`·`cover`·`leaks` 초안을 대화로 보여 줌(히엠 → 현 → 베르 → 한비 → 안주)
- [ ] 사람이 고친 내용을 `seed/personas.json`에 반영, `pytest -q`
- [ ] 바뀐 `charm`·`emotion` 문구도 같은 자리에서 확인

### Task 12: 예시 은행 채우기

- [ ] 멤버마다 태그 묶음 단위 30개 안팎 초안(멤버의 시간 4 × 주요 사건) → 사람이 고름 → 은행 반영
- [ ] 묶음마다 `python scripts/check_against_raw.py` → 걸린 id는 다시 씀
- [ ] 멤버당 150개 안팎, 합동 50개 안팎까지 반복. `layer` 비율(`cover` ~20, `leak` ~10) 확인

### Task 13: 일정·사건 풀 채우기

- [ ] 멤버의 시간마다 천국 일정 초안(연습·밥·동네 행사·숙소), 08편 뒤 인간 세계 일정 초안 → 사람이 고침
- [ ] 사건 풀 40개 안팎 초안(앱 이상, 늦잠, 간식 쟁탈, 소품 고장, 위드 쪽 소식 등)과 멤버별 시점 힌트 → 사람이 고침

### Task 14: 정본 반영과 마무리

- [ ] 사람이 정한 문구로 `canon.json`에 `rule.light_bands` 추가(빛의 결: `reveal_after_seq: 0`, 안주와의 연결: `layer: production`, `null`)
- [ ] 누설 시험(`test_no_production_terms_in_prompt` 등)에 새 제작 사실 문구가 프롬프트에 없는지 추가
- [ ] 기획서 '페르소나 명세' 탭 반영 여부를 사람에게 묻기
- [ ] `docs/handoff.md`·`docs/units.md` 상태 갱신, 커밋
