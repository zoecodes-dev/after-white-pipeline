# 코드 요약: u4-broadcast (bolt 5)

## 결과

답장 접수·위기 안내·선택, 멤버별 방송 파이프라인, 전송 게이트(선택적 검사 모델 포함), SSE 서버, 실행 기록을 만들었다. 실제 모델과 API는 부르지 않았다.

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 파일 | `src/afterwhite/replies.py`, `src/afterwhite/server.py`, `scripts/measure_broadcast.py`, `tests/test_replies.py`, `tests/test_server.py` |
| 수정 | `broadcast.py`, `guard.py`, `llm.py`, `evaluation.py`, `memory.py`, `schema.sql`, `pyproject.toml`, `.github/workflows/test.yml`, `scripts/run_eval.py`, `EXPERIMENTS.md`(#11), 시험 3개 파일 |

`seed/`, `retrieval.py`, `split_messages_stream` 본문은 바꾸지 않았다.

## 계획·계약과 다른 점

- 숨은 말이 섞인 답장은 반응 대상에서 뺀다(ADR-010보다 좁다).
- `react`가 예외를 던지지 않아(계약 C1) `evaluation.py`, `run_eval.py`도 고쳤다.
- 순환 import를 피해 `Meter`를 `llm.py`로 옮겼다.
- 성을 뗀 이름 대조는 게이트와 기억 저장이 함께 쓴다.
- 생성 프롬프트가 답장을 한 줄 인용으로 감싼다. 평가 프롬프트도 같이 바뀐다.
- 위기 답장 저장이 실패하면 503 대신 109 안내를 돌려준다.
- 측정 스크립트는 `MEASURE_DATABASE_URL`이 따로 필요하다.

## 검토 지적 수정 (Step 20~24)

- 숨은 내용 대조: `hidden_hits`가 낱말 대조에 `leak_hits`를 합친다. `leak_hits`가 비어 있으면 서버가 시작하지 않는다. 혼자 시험할 때만 `ALLOW_KEYWORD_GATE=1`.
- `risky`에 잘못된 값이 섞여도 번호로 읽히는 것은 후보에서 뺀다.
- 발행 잠금 안의 DB 작업에 3초 상한.
- 처음 연결한 시청자에게 마지막 id를 내려 재접속 때 빠진 메시지를 받게 한다.
- 계획 밖 수정: `canon_violations`는 정본 문장을 거를 때 `member_id`를 넘기지 않는다(`leak_hits`를 쓴 뒤 판정 프롬프트의 목록이 비는 것 방지).

## 시험 결과

최종 실행(2026-12-09, 로컬 PostgreSQL 17 + pgvector): 전체 DB 포함 542 passed, 25 skipped. DB 없이 485 passed, 82 skipped.

## 실행하지 않은 시험

| 대상 | 이유 |
|---|---|
| `leak_hits` 11건, 검색 14건 | 사람이 아직 쓰지 않음 |
| 실제 모델·API, `bge-m3`, `hybrid` 검색 | 키·로컬 모델 미사용 |
| 첫 메시지 p50/p95 | 측정 스크립트는 가짜 모델로만 확인 |
| CI, 실제 `uvicorn` 명령 실행 | 돌리지 않음 |
| HTTP DB 시험 4개의 실패 확인 | DB 없이 Red를 돌려 확인 못 함. 실시간 전달 시험 1개는 구현 뒤에 추가 |

## 남은 한계

- `run_eval.py`는 새 게이트를 부르지 않는다. U6 누설률 전에 연결해야 한다.
- 마이그레이션이 없다. 기존 DB에는 `broadcast_runs`, `broadcasts.run_id`를 직접 적용하고, 서버 전에 `ingest`가 필요하다.
- 선택·검사 모델의 토큰은 남지 않는다. 차단으로 끊긴 생성은 `NULL`이다.
- 위기 신호, 비밀 암시, 이름 대조는 낱말 규칙이라 놓치고 넘치게 잡는다.
- 대기열이 프로세스 안에 있어 재시작하면 사라진다. 도배 제한이 없고 한 위드가 3자리를 모두 가져갈 수 있다.
- 기억 저장이 끝나야 다음 답장을 처리한다.
- SSE 재전송은 최근 500개까지다.
- `leak_hits`를 쓰기 전까지 숨은 내용 대조는 낱말 수준이다. 나뉜 메시지를 이어 붙여 대조하지 않는다.
- `leak_hits`는 시작 검사의 빈 입력(`""`, 회차 0, 멤버 없음)을 견뎌야 한다. 지식 한계는 위드 답장에도 적용된다.
- 측정 스크립트와 `gate` 없는 `react`는 시작 검사를 거치지 않는다.
- `risky`에 번호가 하나도 없으면 아무것도 빼지 않는다.
- 3초 상한에 걸려도 저장은 끝났을 수 있다. 그 메시지는 실시간 전달 없이 `error`로 남는다. `start_run`, `finish_run`에는 상한이 없다.
