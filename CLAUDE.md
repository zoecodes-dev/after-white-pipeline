# AFTER WHITE IP 메모리 파이프라인

연재형 가상 아이돌 IP(AFTER WHITE)의 정본·제작·팬 기억을 관리하고, 멤버 다섯 명이 버블형 방송으로 위드(팬)에게 반응하는 시스템.
스택: Python, PostgreSQL(pgvector).

## 작업 방식: AI-DLC
- 작업은 `docs/units.md`의 bolt 단위로 한다. bolt를 시작할 때 계획을 먼저 보여주고 승인을 받은 뒤 구현한다.
- 테스트를 먼저 쓴다. `pytest`가 항상 통과한 상태로 커밋한다.
- 설계를 바꾸면 `EXPERIMENTS.md`(무엇을 봤나·가설·바꾼 것·결과·결정)에 한 줄 남긴다.
- 핵심 함수(공개 범위 검색 SQL, 병렬 검색, 스트림 분할, RRF, 스포일러 검사)는 사람이 먼저 손으로 쓴다. 그 부분은 대신 쓰지 말고 리뷰만 한다.

## 바꾸면 안 되는 것
- `seed/canon.json`, `seed/personas.json`이 기준이다. 코드가 명세를 따르고, 명세를 코드에 맞춰 바꾸지 않는다. 명세 변경은 사람이 결정한다.
- 제작 전용 정보(`reveal_after_seq: null`, `production_only`, `production_note`)는 어떤 프롬프트에도 들어가지 않는다. 관련 테스트(`test_no_production_terms_in_prompt`, `test_prompt_never_contains_hidden_facts`)를 약하게 만들지 않는다.
- 비밀이 있다는 사실도 확인해주지 않는다(거절도 스포일러다).
- 대화는 버블형 방송: 멤버가 모두에게 보내고, 답장 몇 개를 골라 반응하면 모두가 본다. 1:1 챗봇으로 바꾸지 않는다.
- 구독 로그인 백엔드(claude, codex, gemini CLI)는 본인 테스트 전용. 다른 사람이 쓰는 배포 경로에 연결하지 않는다. 배포는 API 키 백엔드.

## 명령
- 설치: `python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev,llm]"`
- 테스트: `pytest -q`
- 평가: `python scripts/run_eval.py --backend claude --model sonnet` (결과는 `runs/`)

## 구조
- `schema.sql` 정본·제작·팬 3층 + 세계 상태 + 방송 + 평가 기록
- `src/afterwhite/` canon(공개 범위), persona(카드 조립), checks(말투·버릇 검사), world(세계 상태), llm(백엔드 6종), broadcast(메시지 단위 스트리밍 반응)
- 기획 문서(세계관, 페르소나 명세 원문)는 claude.ai 문서에 있다. 필요한 내용은 seed/*.json에 이미 옮겨져 있다.

## 글쓰기
- 주석과 문서는 한국어. 사용자에게 보이는 문장은 두괄식, 짧게.
