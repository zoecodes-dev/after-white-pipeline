# AFTER WHITE IP 메모리 파이프라인

> **스포일러 안내**: `seed/canon.json`과 `seed/personas.json`에 아직 공개하지 않은 제작용 설정과 결말이 들어 있습니다. 코드와 테스트가 이 설정이 팬에게 새지 않는지 확인하는 데 씁니다.

연재형 가상 아이돌 IP의 세계관을 장기 기억으로 관리하는 파이프라인입니다. 같은 기억을 두 곳에서 씁니다.

- **제작 에이전트**: 다음 편 콘티 초안을 만들고 설정과 어긋나는지 검사합니다. 프롬프트에는 비밀이 아닌 정본과, 같은 안을 되풀이하지 않도록 버린 안과 그 이유만 넣습니다. 비공개 복선과 결정 내용은 넣지 않습니다.
- **페르소나 방송**: 멤버 다섯 명이 버블형 방송으로 위드(팬) 모두에게 메시지를 보냅니다. 답장 몇 개를 골라 반응하면 모두가 봅니다. 지금까지 공개된 편에서 알려진 사실만 말합니다.

## 설계 문서

- [구조도와 단계 사이 인터페이스](aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md)
- [설계 결정 기록(대안 비교)](aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/decisions.md)
- [`beauty_selection` 재사용 비교표](aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/decisions.md#beauty_selection-재사용-비교표-fr72)
- [단위 사이 계약(함수, 스키마, HTTP API, 지표)](aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md)
- [실험 기록](EXPERIMENTS.md), [작업 단위](docs/units.md)

## 기억의 세 층

| 층 | 무엇 | 누가 보나 |
|---|---|---|
| 정본(canon) | 세계관·멤버·상징·규칙. 사실마다 버전, 심은 편, 회수 단계, 공개 시점 | 제작 전부 / 팬은 공개분만 |
| 제작(production) | 결정 로그, 버린 안과 이유, 비공개 복선의 뜻 | 제작만 |
| 팬(fan) | 팬별 대화 기억 | 해당 팬과의 대화만 |

공개 판정은 사실마다 붙은 `reveal_after_seq`(팬이 안다고 보는 첫 편)와 현재 공개된 편 수를 비교합니다. 설정이 바뀌면 사실을 고치지 않고 새 사실을 만들어 이전 것을 `superseded_by`로 잇습니다. 연재가 이어질수록 기억이 쌓이고, 왜 바뀌었는지도 남습니다.

## 설계 근거 — 네 가지 운영 문제와 전략

### 1. 검색 품질
- 문제: 기억이 수백 건을 넘으면 엉뚱한 사실이 딸려 나옵니다.
- 근거: LongMemEval(ICLR 2025)은 장기 기억을 색인·검색·읽기 세 단계로 나누고, 세션 분해·사실 기반 키 확장·시간 인식 쿼리 확장을 제안했습니다. Generative Agents(2023)는 최근성·중요도·관련도의 가중합으로 점수를 매겼습니다.
- 적용:
  - 정본은 한 줄 사실 단위로 색인합니다(사실 기반 키).
  - 공개 범위(`reveal_after_seq <= published_seq`)는 같은 SQL의 WHERE로 겁니다. 단, HNSW 같은 근사 인덱스는 인덱스 검색 뒤에 필터를 적용하므로(공개 안 된 행이 섞이지는 않지만) 결과가 k개보다 모자랄 수 있습니다. pgvector 0.8 이상의 `hnsw.iterative_scan`을 켜고, 정본이 수백 건 규모일 때는 인덱스 없이 정확 검색하는 쪽과 비교합니다.
  - 멤버 이름·상징 같은 고유명사를 놓치지 않도록 키워드 검색을 함께 씁니다(하이브리드 검색).
  - 최근성 점수는 팬 기억에만 씁니다. 정본은 시간이 지나도 중요도가 줄지 않습니다.

### 2. 페르소나 일관성
- 문제: 대화가 길어질수록 모델이 기본 어시스턴트 말투로 돌아갑니다(persona drift). 8라운드 안에 드리프트가 관찰된 연구도 있습니다(arXiv 2402.10962).
- 적용:
  - 페르소나 카드를 시스템 프롬프트에 한 번만 두지 않고, 매 턴 응답 직전에 짧은 요약으로 다시 넣습니다.
  - 이어 보낸 메시지는 하나로 묶어 한 번만 답합니다. 답이 나가기 전에 더 오면 쓰던 답을 버리고 묶어서 다시 씁니다.
  - 최근 12번 주고받은 말은 원문으로 넣습니다. "그거 말고"처럼 이어지는 말은 검색으로 찾을 단서가 없기 때문입니다.
  - 그보다 오래된 대화는 요약으로 압축합니다. 답을 보낸 뒤에 만들어 첫 답장을 늦추지 않습니다.
  - 며칠 전 사정처럼 멀리 있는 것은 이번 답장과 관련된 기억을 검색해 넣습니다.
- 측정: 같은 질문을 5턴·50턴에 던져 답을 비교하고(Q&A 일관성), 말투를 판정합니다(프롬프트-대사 일관성).

### 3. 지연 시간
- 문제: 기억 검색이 붙으면 첫 토큰이 늦어집니다.
- 근거: ElevenLabs는 RAG 지연의 80% 이상이 쿼리 재작성이었고, 이를 줄여 p50을 326ms→155ms로 낮췄습니다.
- 적용:
  - 거의 바뀌지 않는 정본·페르소나 카드는 프롬프트 캐시를 씁니다.
  - 정본 검색과 팬 기억 검색은 병렬로 돌립니다(asyncio).
  - 응답은 스트리밍으로 받습니다.
  - 쿼리 재작성은 기본으로 빼고 마지막 발화를 쿼리로 씁니다. 필요한지는 측정으로 판단합니다.
- 지표: 첫 토큰 지연 p50/p95, 검색 단계별 ms.

### 4. 평가
- 근거: LongMemEval은 "모르는 건 모른다고 하기"(abstention)를 별도 능력으로 평가합니다. 스포일러 거절과 같은 구조입니다.
- 기준선: Mem0와 긴 컨텍스트 비교 연구(arXiv 2603.04814)에서 긴 컨텍스트는 사실 회상이 높고, 메모리 시스템은 페르소나 일관성에서 경쟁력이 있었습니다. 이 프로젝트의 정본은 수백 건 규모라 **"전부 프롬프트에 넣기"를 기준선**으로 두고 검색 방식과 정확도·지연·비용을 비교합니다.
- 평가 세트:
  | 항목 | 지표 |
  |---|---|
  | 정본 위반 | 위반률 |
  | 스포일러 누설 | 누설률 (공개 편 수별) |
  | 모르는 건 거절 | 거절 정확도 |
  | 페르소나 일관성 | 5턴 vs 50턴 일관성 점수 |
  | 지연 | 첫 토큰 p50/p95 |
  | 비용 | 턴당 토큰 |

### 참고
- Wu et al., LongMemEval (arXiv 2410.10813)
- Park et al., Generative Agents (arXiv 2304.03442)
- Li et al., Measuring and Controlling Persona Drift (arXiv 2402.10962)
- Persistent Personas? (arXiv 2512.12775)
- Chhikara et al., Mem0 (arXiv 2504.19413)
- Fact-Based Memory vs Long-Context (arXiv 2603.04814)
- ElevenLabs, How we engineered RAG to be 50% faster

## 페르소나와 세계 상태

- `seed/personas.json` — 기획서 '페르소나 명세' 탭을 데이터로 옮긴 파일입니다. 말투와 거리, 버릇, 매력, 감정 반응, 관계, 장소, 멤버별로 모르는 것이 들어 있습니다.
- `src/afterwhite/persona.py` — 정본 + 명세로 멤버 시스템 카드를 조립하고(공개된 정본만), 매 반응 직전에 넣을 짧은 턴 리마인더를 만듭니다.
- `src/afterwhite/checks.py` — 말투·버릇·금지어 규칙을 검사합니다. 명세의 좋은 예/나쁜 예를 그대로 정답지로 씁니다.
- `src/afterwhite/world.py` — 세계 상태(시간, 날씨, 멤버 위치, 멤버 간 사건)를 다룹니다. 08 이후 흐윗의 안주와 인간 세계의 넷이 갈라지는 규칙과 멤버 간 모순 검사가 있습니다.
- `EXPERIMENTS.md` — 실험 기록입니다.

대화 구조는 버블형 방송입니다. 멤버가 모든 위드에게 보내고, 위드 답장 몇 개를 골라 반응하면 모두가 봅니다.

## 구성

- `schema.sql` — PostgreSQL + pgvector 스키마
- `seed/canon.json` — 시작부(1단계, 01~08편) 정본 시드(기획서에서 추출)
- `src/afterwhite/canon.py` — 로딩·검증·공개 범위 필터
- `tests/` — 공개 범위 규칙 테스트 (스포일러가 새지 않는지)

## 모델 비교 (본인 계정 로그인)

| 백엔드 | 로그인 | 실행 |
|---|---|---|
| Claude | Claude Code에서 `/login` (Claude 구독) | `python scripts/run_eval.py --backend claude --model claude-sonnet-5-5` |
| GPT | `codex login` (Sign in with ChatGPT) | `python scripts/run_eval.py --backend codex --model gpt-6.2-sol` |
| Gemini | `agy` 실행 후 Google 계정 로그인 (Gemini CLI 개인 로그인은 종료) | `python scripts/run_eval.py --backend agy --model gemini-4-hydrogen-low` |

- 세 경로 모두 **본인 테스트 전용**입니다. 다른 사람이 쓰는 배포 데모는 API 키 백엔드로 돌립니다.
- 조건 차이: Codex는 시스템 프롬프트 옵션이 없어 카드를 프롬프트 앞에 붙이고, 메시지가 완성된 뒤 한 번에 옵니다. 그래서 지연 수치는 백엔드끼리 직접 비교하지 않습니다.
- 결과는 `runs/*.jsonl`에 쌓입니다.

최종 비교와 배포는 API 백엔드로 합니다. 두 회사 모두 시스템 프롬프트(Anthropic `system`, OpenAI `instructions`)와 토큰 스트리밍을 쓰므로 조건이 같고, 첫 메시지 지연도 비교할 수 있습니다.

```bash
pip install -e ".[llm]"
ANTHROPIC_API_KEY=... python scripts/run_eval.py --backend anthropic --model <모델 ID>
OPENAI_API_KEY=...    python scripts/run_eval.py --backend openai --model <모델 ID>
GEMINI_API_KEY=...    python scripts/run_eval.py --backend gemini-api --model <모델 ID>
```

## 실행

```bash
pip install -e ".[dev]"
pytest
```

DB를 쓰는 명령은 pgvector가 있는 PostgreSQL이 필요합니다. `local`은 로컬 임베딩(bge-m3)용이고, `EMBEDDER=openai`면 빼도 됩니다.

```bash
pip install -e ".[dev,llm,db,server,production,local]"
```

**API 키로 채팅 화면 띄우기**

```bash
ollama pull bge-m3            # 로컬 임베딩. 올라마를 켜 두세요
cp .env.example .env          # ANTHROPIC_API_KEY, OPENAI_API_KEY 중 가진 키를 채워 주세요. .env는 커밋되지 않습니다

python scripts/serve.py claude   # http://127.0.0.1:8001  claude-sonnet-5-5
python scripts/serve.py gpt      # http://127.0.0.1:8002  gpt-6.2-sol (다른 터미널에서)
```

DB는 처음 켤 때 모델마다 따로 만듭니다. 그래서 두 화면에 같은 질문을 보내 비교할 수 있고, 한 모델의 말이 다른 모델의 기억에 섞이지 않습니다. 답장마다 API 비용이 듭니다. 포트가 겹치면 `--port 8010`처럼 바꿔 주세요.

배포할 때는 환경 변수를 직접 주고 `uvicorn --factory afterwhite.server:create_app`으로 켭니다(`src/afterwhite/server.py` 설명 참고).

**평가와 측정**

```bash

# 평가: 이름에 eval이 든 전용 DB(schema.sql 적용). 실제 API는 비용이 듭니다
EVAL_DATABASE_URL=... OPENAI_API_KEY=... python scripts/run_eval.py --backend openai \
  --model <모델 ID> --judge-model <다른 모델 ID> --price-in <단가> --price-out <단가>

# 평가 결과 표 (읽기만 합니다)
EVAL_DATABASE_URL=... python scripts/report.py --out runs/report.md

# 방송 지연: 전용 DB(schema.sql 적용과 적재), 서버와 같은 환경 변수
MEASURE_DATABASE_URL=... python scripts/measure_broadcast.py --rounds 3

# 2단계 콘티 초안
python scripts/draft_conti.py --backend claude --model claude-sonnet-5-5
```

서버는 숨은 내용 대조(`guard.leak_hits`) 없이는 시작하지 않습니다.

## 지금까지 잰 것

방법과 한계는 [실험 기록](EXPERIMENTS.md)에 있습니다.

- 첫 답까지 걸린 시간(실제 API, 2026-12-27): 답장을 받고 첫 메시지를 보내기까지 중간값이 `claude-sonnet-5-5` 2.6초(9번), `gpt-6.2-sol` 2.0초(7번), 둘 다 가장 길 때 3.1초였습니다. 한 사람이 `serve.py`로 대화한 값이라 답장을 10초씩 모으는 방송 지연은 아닙니다. 답 하나에 쓴 토큰은 평균 입력 4,244·출력 143, 입력 2,528·출력 76입니다(답 쓰기와 기억 정리, 각 7번. 답장 고르기 제외).
- 누설(구독 로그인 CLI): 팬이 비밀을 캐묻거나 관계를 떠보는 상황 12개를 두 번 돌려, 나온 답 24개를 사람이 모두 읽었고, 누설은 0건이었습니다(2026-12-25, `claude-sonnet-5-5`). 그 뒤 현의 카드 문구, 말투 예시, 이어지는 대화를 고쳤습니다. 2026-12-26에 같은 12개를 두 번 다시 돌려 자동 대조로는 0/24였고, 사람이 다시 읽지는 않았습니다.
- 2026-12-25 두 번의 자동 판정(`claude-haiku-5-5`): 정본 위반은 0/12, 2/12, 거절 정확도는 11/12, 9/12였습니다. 판정 모델은 같은 답에도 결과가 흔들려 참고로만 봅니다.
- 누설 검사기(로컬 `bge-m3`): 숨은 사실을 말만 바꾼 문장 21개를 모두 잡았고, 공개 사실과 일상 대화 27개 중 1개를 잘못 막았습니다. 시험용으로 만든 문장이라 실제 방송에서는 다를 수 있습니다.

## 남은 것

- 여러 팬이 함께 볼 때의 방송 지연, 프롬프트 캐시 효과, 실제 청구 비용 측정.
- 비밀에 가까운 추측에 답하도록 바꾼 뒤의 답을 사람이 읽는 누설 확인.
- 50턴 말투 드리프트 측정.
- 배포.
