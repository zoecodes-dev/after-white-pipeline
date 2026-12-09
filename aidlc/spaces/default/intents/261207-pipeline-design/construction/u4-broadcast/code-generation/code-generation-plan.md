# 코드 생성 계획: u4-broadcast (bolt 5, 마감 12/19)

## Summary

- Builds: 답장 접수·위기 안내·선택, 멤버별 방송 파이프라인, 전송 게이트(선택적 검사 모델 포함), SSE 서버, 실행 기록
- Touches: 새 `replies.py`, `server.py`, `scripts/measure_broadcast.py`, `broadcast.py`, `guard.py`, `schema.sql`, `pyproject.toml`(FastAPI·uvicorn), `tests/`
- Tests: 약 36개 (단위 28, DB·HTTP 연동 8), 가짜 모델만 사용

## 정한 것 (바꾸려면 승인 전에 말해 주세요)

- **검사 모델**: `CHECKER_MODEL`을 넣을 때만 켠다. 기본은 코드 검사만 한다.
  - 순서: 코드 검사를 통과한 메시지만 검사 모델에 보낸다. 숨은 낱말에 걸린 글은 어떤 모델에도 보내지 않는다.
  - 보는 것: 비밀이 있음을 암시하는 말, 이번 위드의 개인 정보를 돌려 말하는 것. 입력은 위드 답장과 메시지뿐이고 숨은 사실은 주지 않는다.
  - 켠 상태에서 2초 안에 답이 없거나 못 읽으면 **차단**한다(게이트는 실패하면 막는다는 설계).
  - 메시지마다 호출이 하나 늘어 지연과 비용이 오른다. 켰을 때와 껐을 때를 `stage_ms.check`와 차단 수로 비교해 결정한다.
- **개인 정보 되풀이**: 게이트는 이번 답장에서 뽑힌 이름·학교·사는 곳만 대조한다. 세 글자 이름은 성을 뗀 두 글자도 대조한다(u2 재검토 지적).
- **위기 신호**: 낱말 규칙이다. 돌려 말한 표현은 놓친다. "절대 사라지지 마" 같은 팬의 말은 걸리지 않는 시험을 둔다.
- **설치**: `server` extra로 `fastapi`, `uvicorn`을 더하고 `.venv`에 설치한다.
- **지연 측정**: 가짜 모델로 측정 스크립트가 도는 것까지만 확인한다. 실제 p50/p95는 API 키로 직접 돌려야 한다.

## 사람이 쓰는 것

`guard.leak_hits`(숨은 사실 + 지식 한계 대조). AI는 서명, `handwritten` 시험까지만 만든다. 쓰기 전에는 지금의 낱말 대조로 돈다.

## 구현 단계

접수 → 게이트 → 파이프라인 → 서버 순서다.

- [x] Step 1: 설정 골격. `replies.py`, `server.py` 자리, `pyproject.toml`의 `server` extra, 설치. (FR4)
- [x] Step 2: 시험 실행 확인. 시작 전 전체 시험(DB 없이 360 passed, 61 skipped)을 확인한다. (NFR4)
- [x] Step 3: 데이터 모델 Red. 표·열 시험. (NFR6)
- [x] Step 4: 데이터 모델 Green. `schema.sql`: `broadcast_runs(run_id, member_id, reply_id, reply_rank, published_seq, status, sent_count, blocked_count, stage_ms, tokens_in, tokens_out, error, started_at)`, `broadcasts.run_id`(계약 C5).
- [x] Step 5: 접수·선택 Red. 길이 300자, 위기 답장은 `risky`로 저장하고 대기열에서 제외, 규칙 후보 8개, 작은 모델이 번호로 최대 3개, 2초 초과·형식 오류는 규칙 상위, **선택 프롬프트에 숨은 내용 없음**, 답장은 인용으로 감쌈. (FR4.1, FR4.6, NFR1)
- [x] Step 6: 접수·선택 Green. `replies.py`.
- [x] Step 7: 정리.
- [x] Step 8: 게이트 Red. 비밀 암시 거절 표현, 개인 정보 되풀이(성 뗀 이름 회귀), 검사 모델 켬·끔, 실패 시 차단, **검사 모델 프롬프트에 숨은 내용 없음**, 차단 사유가 프롬프트에 안 들어감, `leak_hits`의 `handwritten` 시험. (FR4.3, FR4.4, NFR1)
- [x] Step 9: 게이트 Green. `guard.py`의 `check_message` 확장, `Guard(checker=None)`, `leak_hits` 서명.
- [x] Step 10: 정리.
- [x] Step 11: 파이프라인 Red. `react`의 `gate`, `on_message`, `regenerate`, `timeouts`, 첫 메시지 전에 막히면 1회 재생성, 시간 초과·오류는 예외 대신 결과로, 멤버별 대기열 격리, 저장·전달 순서, `BroadcastRun` 상태 우선순위, 추출 호출 토큰 합산. (FR4.2~FR4.5, NFR6)
- [x] Step 12: 파이프라인 Green. `broadcast.py`(계약 C1).
- [x] Step 13: 정리. `test_prompt_never_contains_hidden_facts`, `test_no_production_terms_in_prompt`는 손대지 않는다.
- [x] Step 14: HTTP Red. `POST /replies`(모르는 필드 거절, 위기 안내 109), `GET /stream`(`Last-Event-ID` 재전송, 중복 없음, 위드 정보 없음), `GET /health`, CLI 백엔드·키 없음이면 시작 실패. (FR4.7, NFR5)
- [x] Step 15: HTTP Green. `server.py`(계약 C6). 시작할 때 임베더를 한 번 불러 두고 `RETRIEVAL` 설정을 읽는다.
- [x] Step 16: 정리.
- [x] Step 17: 측정 스크립트 `scripts/measure_broadcast.py`: 첫 메시지 p50/p95, 선택·검색·생성·검사·전송 시간. (NFR2)
- [x] Step 18: 환경 설정. CI에 `server` extra를 설치한다.
- [x] Step 19: 문서. `EXPERIMENTS.md` 한 줄, `code-summary.md`, `traceability.json`.

웹 화면은 범위 밖이고 SSE API까지다.

## 검토 지적 수정 (Request Changes)

각 단계는 실패하는 시험을 먼저 쓰고 고친다. 시험 파일과 실행 명령은 `unit-test-instructions.md` 그대로다.

- [x] Step 20 (심각): `hidden_hits`가 `leak_hits`를 부르고 낱말 대조와 합친다. `NotImplementedError`면 낱말 대조만 쓴다. `leak_hits`가 비어 있으면 서버는 시작을 거절하고, `ALLOW_KEYWORD_GATE=1`(혼자 시험용)일 때만 경고를 남기고 시작한다. 측정 스크립트는 가짜 모델이라 그대로 돈다. (NFR1, NFR5)
- [x] Step 21 (큼): 선택 모델의 `risky`에 잘못된 값이 섞여도 올바른 번호는 후보에서 뺀다. 재현한 사례를 회귀 시험으로 둔다. (FR4.1)
- [x] Step 22 (작음): 발행 잠금 안의 DB 저장·조회에 시간 상한(3초, 가정)을 둔다. 한 번의 멈춤이 다른 멤버를 계속 막지 않는다. (FR4.2, FR4.5)
- [x] Step 23 (작음): 메시지를 한 번도 못 받은 시청자도 재접속 때 사이 메시지를 받게 연결 시점의 마지막 id를 알려 준다. (FR4.7)
- [x] Step 24: 전체 시험 통과 확인.

## Testing Contract

```json
{
  "version": 1,
  "methodology": "tdd",
  "source": "project",
  "ordering": "테스트를 먼저 쓰고 실패를 확인한 뒤 구현하고 정리한다.",
  "scope": "bugfix",
  "test_strategy": "standard",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "project",
      "text": "- **Methodology**: TDD\n- **Ordering**: 테스트를 먼저 쓰고 실패를 확인한 뒤 구현하고 정리한다.\n- `pytest`가 통과한 상태로만 커밋한다. (출처: 루트 `CLAUDE.md`)"
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Include a targeted regression for the bug or vulnerability.",
      "Keep the existing test suite green."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "tdd",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - Red: write the failing tests and record the failing command output.",
      "Data model / database behavior - Green: implement only enough behavior to pass.",
      "Data model / database behavior - Refactor: improve the implementation while tests stay green.",
      "Repository / data access - Red: write the failing tests and record the failing command output.",
      "Repository / data access - Green: implement only enough behavior to pass.",
      "Repository / data access - Refactor: improve the implementation while tests stay green.",
      "Business logic - Red: write the failing tests and record the failing command output.",
      "Business logic - Green: implement only enough behavior to pass.",
      "Business logic - Refactor: improve the implementation while tests stay green.",
      "API / endpoint - Red: write the failing tests and record the failing command output.",
      "API / endpoint - Green: implement only enough behavior to pass.",
      "API / endpoint - Refactor: improve the implementation while tests stay green.",
      "Frontend behavior - Red: write the failing tests and record the failing command output.",
      "Frontend behavior - Green: implement only enough behavior to pass.",
      "Frontend behavior - Refactor: improve the implementation while tests stay green.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:a760c074faf1d487aad9b854e07883cd78f46639e166bdaecd68a6edba9c1b40",
  "contract_sha256": "sha256:fd95e8f9524970ddc50451efc28dc9d8f7ba907d33403e6db3cfe3f38dd1ede1"
}
```
