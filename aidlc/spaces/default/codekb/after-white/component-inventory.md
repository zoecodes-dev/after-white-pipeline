# 컴포넌트 목록

## 코드 컴포넌트

### canon
- 책임: 정본 로딩·검증·공개 범위 필터 (`Audience`, `Fact`, `Canon`)
- 위치: `src/afterwhite/canon.py`
- 의존: 표준 라이브러리

### persona
- 책임: 명세 검증, 시스템 카드·턴 리마인더 조립, 멤버별 지식 한계 적용
- 위치: `src/afterwhite/persona.py`
- 의존: canon, world

### checks
- 책임: 말투·버릇·금지어 규칙 검사 (멤버별 분기)
- 위치: `src/afterwhite/checks.py`
- 의존: 표준 라이브러리 (명세 dict를 인자로 받음)

### world
- 책임: 시간·날씨·위치·사건, 멤버 간 모순 검사
- 위치: `src/afterwhite/world.py`
- 의존: 없음. 실행 경로에서는 `resolve_locations`만 쓰인다

### llm
- 책임: `Backend` 프로토콜, CLI 4종·API 3종·Fake 백엔드, 출력 파서
- 위치: `src/afterwhite/llm.py`
- 의존: 선택 SDK, 외부 CLI

### broadcast
- 책임: 반응 생성, 메시지 분할, 스포일러 대조, 지연 측정
- 위치: `src/afterwhite/broadcast.py`
- 의존: canon, checks, llm, persona

### run_eval
- 책임: 시나리오 평가 실행·JSONL 기록
- 위치: `scripts/run_eval.py`
- 의존: broadcast, canon, llm, persona

## 데이터·지원 컴포넌트

### schema
- 책임: 3층 기억 + 세계 상태 + 방송 + 평가 기록의 DDL (테이블 17, 뷰 1)
- 위치: `schema.sql`
- 의존: PostgreSQL, pgvector

### seed
- 책임: 코드가 따라야 하는 기준 데이터. 단계 4, 편 8, 엔티티 19, 사실 21(팬에게 끝까지 비공개 9 포함), 결정 7, 멤버 5, 평가 시나리오 10
- 위치: `seed/`
- 의존: 없음. 명세 변경은 사람이 결정한다

### tests
- 책임: 공개 범위·누설 방지·말투·파서·백엔드 인자 검증
- 위치: `tests/`
- 의존: pytest, seed

### docs
- 책임: 설계 근거, bolt 계획, 실험 기록, 작업 규칙
- 위치: `README.md`, `docs/units.md`, `EXPERIMENTS.md`, `CLAUDE.md`
- 의존: 없음

## 아직 없는 컴포넌트
적재 스크립트, 임베딩, 검색(하이브리드·병렬·RRF), 팬·멤버 기억 쓰기, claim 추출, 답장 큐·선택, SSE 서버, LLM 판정, 제작 에이전트, 배포 구성.
