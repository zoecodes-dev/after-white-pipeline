## Developer Code Scan Results

대상: `after-white` (프로젝트 루트), 커밋 `58967a7df42bd9cc16335e4f454c6b91a2a3c593`, 전체 스캔, Standard 깊이. 정적 읽기만 했고 테스트·프로그램은 실행하지 않았다.

### Scan Coverage
- **Analyzed deeply**:
  - `src/afterwhite/`
  - `scripts/run_eval.py`
  - `schema.sql`
  - `seed/`
  - `tests/*.py`
  - `pyproject.toml`
  - `.gitignore`
  - `README.md`
  - `CLAUDE.md`
  - `docs/units.md`
  - `EXPERIMENTS.md`
- **Skimmed only**:
  - `tests/fixtures/` (CLI 원문 3개, 줄 수와 사용 테스트만 확인)
- **Left out**:
  - `.venv/`, `runs/`, `__pycache__/`, `.pytest_cache/`, `src/afterwhite_memory.egg-info/` (gitignore 대상)
  - `.claude/`, `aidlc/` (AI-DLC 설치분)

### Packages Found
- `afterwhite` — 라이브러리 — Python — 정본 공개 범위, 페르소나 카드, 규칙 검사, 세계 상태, LLM 백엔드, 방송 반응
- `scripts/run_eval.py` — CLI 스크립트 — Python — 시나리오 평가
- `schema.sql` — DDL — PostgreSQL + pgvector — 테이블 17개, 뷰 1개 (적용하는 코드 없음)
- `seed/` — 데이터 — JSON — 정본, 페르소나 명세, 평가 시나리오

### Build System
- **Type**: `pyproject.toml` + pip (`[build-system]` 표 없음, lock 파일 없음)
- **Config Files**: `pyproject.toml`, `.gitignore`
- **Build Dependencies**: `broadcast` → `canon`, `checks`, `llm`, `persona`; `persona` → `canon`, `world`; `canon`, `checks`, `world`, `llm`은 내부 의존 없음; 순환 없음

### APIs Discovered
- HTTP/RPC API — 없음
- CLI — `scripts/run_eval.py` — 옵션 5개
- 내부 Python API — `Backend.stream`, `react`, `system_card`, `turn_reminder`, `check`, `Canon`, `WorldState`
- 외부 호출 — CLI subprocess 4종(claude, codex, gemini, agy), API SDK 3종(Anthropic, OpenAI, Google GenAI)

### Frameworks & Libraries
- Python — `>=3.11` — 런타임 (필수 의존성 0개)
- anthropic `>=0.40`, openai `>=1.60`, google-genai `>=1.0` — `llm` 선택 의존성
- psycopg `>=3.2`, pgvector `>=0.3` — `db` 선택 의존성, import하는 코드 없음
- pytest `>=8` — `dev` 선택 의존성

### Test Coverage
- **Test Directories**: `tests/` (파일 4개, 정적 계산 96케이스, 실행하지 않음)
- **Test Frameworks**: pytest
- **Coverage Config**: absent

### Code Quality Indicators
- **Linting**: 설정 없음
- **CI/CD**: 파이프라인 파일 없음
- **Documentation**: `README.md`, `docs/units.md`, `EXPERIMENTS.md`(6건), 한국어 docstring 양호

### Technical Debt Signals
- DB 계층 전체 부재: `schema.sql`을 쓰는 코드가 없다.
- `broadcast.py:66-73` 스포일러 핵심어가 코드에 하드코딩. seed와 별도의 두 번째 기준이며 제작 전용 용어가 소스에 들어 있다.
- `broadcast.py:55` `spoiler_hits`의 `canon`, `member_id` 인자 미사용.
- `broadcast.py:19`와 `checks.py:30-31`에 같은 분할 정규식 중복, `split_messages`의 `sep` 인자 미사용.
- `world.py`의 `WorldState`·`Claim`·`MemberEvent`는 테스트에서만 쓴다. 실행 경로는 `resolve_locations`만 사용.
- `canon.py:91` `statements()` 호출처 없음, `Canon.decisions`는 읽기만 하고 사용처 없음.
- `react`에 위드 답장 길이 제한, 위기 신호 분리, 개인정보 제거가 코드로 없다 (프롬프트 지시만).
- `run_eval.py`에 케이스별 예외 처리가 없어 백엔드 실패 1건이 전체 실행을 중단한다.
- `CodexCLIBackend._args`에 샌드박스 플래그가 없어 사용자 설정 기본값에 의존한다.

## Handoff Summary
- **Intent-relevant finding**: 파이프라인에서 구현된 구간은 "카드 조립 → 생성 → 메시지 분할 → 스포일러 핵심어 검사 → 말투 검사"(`broadcast.py:84-103`)뿐이다. 적재·임베딩·검색·기억 쓰기·큐·전송·판정 평가는 비어 있고, beauty selection 파이프라인을 가져온다면 이 빈 구간이 후보 지점이다. 해당 프로젝트는 이 저장소에 없어 실제 재사용량은 판단할 수 없다.
- **Risks / follow-up**:
  - 검색 SQL은 `reveal_after_seq` 외에 `layer`, `superseded_by`, 멤버별 `knowledge_limits`(`persona.py:44-53`)를 반영해야 한다. `chunks`에는 `layer`·멤버 한계 컬럼이 없고 `schema.sql:101-105` 주석 규칙에도 빠져 있다.
  - 사람이 손으로 쓰기로 한 함수(검색 SQL, 병렬 검색, 스트림 분할, RRF, 스포일러 검사)는 설계에서 작성자를 사람으로 남겨야 한다. 외부 코드 이식으로 대체하면 안 되는지 사람 확인 필요.
  - 임베딩 모델 미정 (`chunks`, `fan_memories`가 `vector(1024)` 고정).
