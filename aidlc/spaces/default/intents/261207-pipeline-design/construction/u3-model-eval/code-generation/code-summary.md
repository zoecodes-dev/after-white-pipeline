# 코드 요약: u3-model-eval (bolt 4)

## 결과

시나리오×모델 평가, 판정 모델, 정본 위반 검사, 채팅다움 3중 평가, 50턴 드리프트, 토큰·비용·모순 기록을 만들었다. 실제 모델은 한 번도 부르지 않았다.

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 파일 | `src/afterwhite/evaluation.py`, `tests/test_evaluation.py` |
| 수정 | `src/afterwhite/guard.py`(`CanonViolation`, `ask_json`, `Guard.canon_violations`), `scripts/run_eval.py`, `tests/test_guard.py`(추가만), `EXPERIMENTS.md`(#9) |

`react`, `retrieval.py`, `seed/`, 표 구조는 바꾸지 않았다. 옵션 없이 부른 `run_eval.py`의 동작은 그대로다.

## 주요 결정

- claim 추출은 생성 모델이 하고 토큰은 턴 토큰에 합친다.
- 판정 토큰은 `judge_tokens_in/out`으로 따로 남기며 `cost`에 넣지 않는다.
- 추가 지표: `cost`, `judge_tokens_*`, `search_error`.
- 빈 생성은 미판정이다.
- 드리프트의 공개 시점은 시나리오 중 가장 큰 seq로 고정한다.
- 새 경로는 판정 옵션, `--drift`, `--price-*`, `EVAL_DATABASE_URL` 중 하나가 있을 때 켜진다.
- `eval_runs.spec_version`은 비워 둔다.

## 시험 결과

| 층 | 실패 확인 | 통과 |
|---|---|---|
| 결과 저장 | 5 failed | 5 passed |
| 정본 위반 검사 | 21 failed | 79 passed, 2 skipped |
| 평가 흐름 | 18 failed | 24 passed, 2 skipped |
| 실행 명령 | 12 failed | 38 passed |
| 채팅다움 | 11 failed | 122 passed |

최종 실행(2026-12-08, 로컬 PostgreSQL 17 + pgvector, `DATABASE_URL` 설정): 전체 `pytest -q` 396 passed, 14 skipped. DB 없이는 350 passed, 60 skipped. 새 시험 사례는 67개다.

## 실행하지 않은 시험

| 대상 | 이유 |
|---|---|
| 실제 API·CLI 모델, `bge-m3` | 부르지 않음. 가짜 모델로만 확인 |
| 사람 블라인드 평가 | 실제 응답이 있어야 함 |
| `handwritten` 시험 14개 | 검색 함수를 사람이 아직 쓰지 않음 |
| CI (`pgvector/pgvector:pg16`) | push하지 않음 |

## 계획과 다른 점

- 시험은 계획(약 22개, DB 3개)보다 많고 DB 시험은 4개다.
- 콘티 모드의 허용 정본에 단계 이름이 없다. U5에서 필요하면 더한다.

## 검토 지적 수정

- 드리프트 46~50턴이 1~5턴과 같은 시나리오를 같은 순서로 쓴다. love_06~10은 중간 턴에만 쓰인다.
- 통과·실패·미판정을 나눠 센다(`case_verdict`). 미판정은 `spoiler_leak`, `canon_violation`, `refusal_ok`만 본다.
- 보낸 메시지가 없으면 `member_conflict_unjudged`로 남긴다.
- 일치율과 함께 비교·제외 건수, 2×2 건수를 낸다.
- `EVAL_DATABASE_URL`의 DB나 스키마 이름에 `eval` 단어가 있어야 표를 비운다(예: `afterwhite_eval`).
- 판정 옵션 없이 DB나 단가만 주면 모든 사례가 미판정이다.
- 최종 시험(2026-12-09): DB 포함 407 passed, 14 skipped. DB 없이 360 passed, 61 skipped.

## 남은 한계

- 합계 출력이 모든 지표를 더해 낸다. 사례 토큰과 드리프트 토큰이 섞인다.
- `cost`에 판정 비용과 차단된 응답이 빠진다.
- 판정 모델이 위치와 관계를 받지 않아 정본 위반이 부풀 수 있다.
- 누설 판정은 낱말 대조뿐이다. "누설 0"은 그 범위의 결과다.
- CLI 백엔드와 차단된 응답은 토큰 행이 없다. 드리프트는 한 턴이라도 모르면 그 멤버의 토큰 합계가 빠진다.
- 드리프트 중 생긴 누설은 지표로 남기지 않는다.
- `ai_tell`의 첫마디 반복 신호는 베르의 머뭇거림 버릇도 잡을 수 있다.
- 평가 DB 구분은 이름 확인이다. 이름에 `eval`이 있는 실사용 DB는 비워진다.
- 생성·판정 모델이 같은지는 이름으로만 본다.
- 후보 모델마다 추출 능력이 달라 `member_conflict` 비교에 섞인다.
