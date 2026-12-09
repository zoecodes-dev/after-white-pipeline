# 코드 요약: u2-memory (bolt 3)

## 결과

멤버 기억·팬 기억 저장과 회상, 세계 상태 저장과 모순 기록, `guard.py` 분리, 백엔드 토큰 사용량 보고를 만들었다. `remember`를 부르는 방송 서버는 U4 범위라 아직 없다.

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 코드 | `src/afterwhite/memory.py`, `src/afterwhite/guard.py` |
| 새 시험 | `tests/test_guard.py`, `tests/test_memory.py`, `tests/test_world_store.py`, `tests/test_usage.py` |
| 수정 | `schema.sql`, `src/afterwhite/world.py`, `src/afterwhite/llm.py`, `src/afterwhite/broadcast.py`, `tests/test_broadcast.py`(추가만), `EXPERIMENTS.md`(#8) |

삭제한 파일은 없다. `seed/`, `retrieval.py`는 건드리지 않았고 `spoiler_hits`는 본문 그대로 옮겼다.

## 주요 결정

- 추출 JSON에 `salience`를 넣었다. 점수식에 쓰는데 값을 정하는 곳이 없었다.
- 아직 아무도 말하지 않은 `doing`은 모순으로 세지 않는다.
- 위치 값은 그 공개 시점에 알려진 장소와 `elsewhere`만 받는다.
- 숨은 낱말이 든 메시지는 저장과 추출에서 뺀다. 그런 답장은 팬 기억도 만들지 않는다.
- 팬 기억은 답장의 이름·학교·사는 곳이 맥락에 옮겨 적힌 경우에도 버린다.
- 멤버 기억은 반응 한 번에 한 행이다. salience 열이 없어 점수는 유사도와 최근성만 쓴다.
- 사용량: Anthropic 입력에 캐시 토큰, Gemini 출력에 생각 토큰을 더한다. OpenAI는 `response.incomplete`에서도 보고한다. `AnthropicAPIBackend`에 `client=` 인자를 더했다.

## 시험 결과

| 층 | 실패 확인 | 통과 |
|---|---|---|
| 데이터 모델 | 3 failed | 19 passed |
| 세계 상태 저장 | 수집 오류 1 (ImportError) | 127 passed |
| 기억 저장·회상 | 수집 오류 1 (ImportError) | 32 passed |
| 업무 로직 | 수집 오류 4 (ImportError) | 206 passed |
| 정리 중 결함(salience `NaN`) | 1 failed | 통과 |

최종 실행(2026-12-08, 로컬 PostgreSQL 17 + pgvector, `DATABASE_URL` 설정): 전체 `pytest -q` 288 passed, 14 skipped. DB 없이는 255 passed, 47 skipped. 새 시험은 64개다.

## 실행하지 않은 시험

| 대상 | 이유 |
|---|---|
| `handwritten` 표시 시험 14개 | 검색 함수를 사람이 아직 쓰지 않음 |
| 실제 모델·API | 부르지 않음. 추출 품질과 사용량 필드는 가짜 객체로만 확인 |
| CI (`pgvector/pgvector:pg16`) | push하지 않음 |

## 계획과 다른 점

- `spoiler_hits` 이동과 `Guard.hidden_hits`는 회상에 필요해 Step 9에서 했다(계획은 Step 12).
- CI 워크플로는 바꿀 것이 없어 그대로 둔다.

## 검토 지적 수정 (R-01, R-02, R-04)

- `personal_info_hits` 패턴을 이름용과 학교·사는 곳용으로 나누고 멤버 이름·별칭과 흔한 말을 제외했다. 제외 목록의 멤버 이름은 `guard.py`에 적었고 seed와 어긋나면 시험이 실패한다.
- 멤버 기억에 저장하기 전에도 개인 정보가 든 메시지를 뺀다(`repeats_personal_info`).
- 팬 맥락은 한 줄 200자로 자르고 `[기억]` 칸에 참고 인용임을 적었다.
- 수정 대상: `guard.py`, `memory.py`, `broadcast.py`, `tests/test_guard.py`, `tests/test_memory.py`, `tests/test_broadcast.py`
- 최종 시험(2026-12-08): DB 포함 329 passed, 14 skipped. DB 없이 287 passed, 56 skipped.

## 남은 한계

- 개인 정보 정규식이 놓치는 표현: `민지라고 해`, `저 민지예요`, `마포 살아`, `한빛중이야` 등. 멤버 이름·별칭과 같은 팬 이름(`한비`, `여름`, `가을`, `봄`)도 놓친다.
- 오탐: `난 감기야`, `나는 바보야`, `냉동고야` 등. 그런 말은 기억에 남지 않는다. U4 방송 게이트가 이 함수를 그대로 쓰면 멤버 메시지가 막힐 수 있다.
- 팬이 성까지 말하면(`저는 김민지예요`) 멤버가 이름만 부른 말(`민지야`)은 걸러지지 않아 다른 팬에게 회상될 수 있다. `민지라서`, `민지거든`처럼 말끝이 붙은 이름도 같다(재검토 지적).
- 이름이 아닌 사정을 멤버가 되풀이하면 걸러지지 않는다.
- claim의 `doing` 값은 개인 정보 검사 없이 `member_state`에 저장된다. 지금 읽는 프롬프트는 없지만 U4에서 넣으면 누설 경로가 된다.
- claim 추출 호출의 토큰은 기록되지 않는다. 중간에 끊긴 생성도 "알 수 없음"이 된다(NFR3).
- 낱말 대조에 안 걸리는 숨은 내용은 저장·회상될 수 있다. `leak_hits`가 필요하다.
- `load_world`는 `member_events`를 읽지 않는다.
- 마이그레이션이 없다. 기존 DB는 새로 만들어야 한다.
