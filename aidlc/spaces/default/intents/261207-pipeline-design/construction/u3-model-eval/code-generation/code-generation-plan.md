# 코드 생성 계획: u3-model-eval (bolt 4, 마감 12/19)

## Summary

- Builds: 시나리오×모델 평가, 판정 모델, 정본 위반 검사, 채팅다움(AI 티) 3중 평가, 50턴 드리프트, 토큰·비용·모순 기록 (실제 모델 실행은 하지 않음)
- Touches: 새 `src/afterwhite/evaluation.py`, `scripts/run_eval.py`, `guard.py`, `tests/` (표 변경 없음)
- Tests: 약 22개 (단위 19, DB 연동 3), 가짜 모델만 사용

## 정한 것 (바꾸려면 승인 전에 말해 주세요)

- **드리프트**: 시나리오 답장 10개를 돌려 가며 멤버당 50턴. 직전에 보낸 메시지 10개를 `recall` 칸으로 넣는다. `react`는 고치지 않는다. 호출이 많아 `--drift`를 줄 때만 돈다.
- **비용**: 단가는 코드에 적지 않고 `--price-in`, `--price-out`(100만 토큰당)으로 받는다. 없으면 토큰만 남긴다.
- **추출 토큰**: `Memory`에 넘기는 백엔드를 감싸 센다. 계약 C3은 바꾸지 않는다(u2 검토 R-05의 평가 쪽 해결).
- **평가 DB**: `EVAL_DATABASE_URL`을 따로 받고 `DATABASE_URL`과 같으면 거절한다. 실행을 시작할 때 그 DB의 `member_state`, `member_memories`, `world_contradictions`를 비운다.
- **말투**: 지금의 `checks.check` 결과를 참고 지표 `voice_violation`으로 남긴다. 판정 모델에 말투 점수를 따로 묻지 않는다.
- **채팅다움(AI 티)**: 셋 다 참고 지표이며 전송을 막지 않는다. 기준은 사람 평가다.
  - 코드 신호 `ai_tell`(걸린 신호 수): 80자 넘는 메시지, 같은 멤버의 첫마디 반복, 모든 응답이 되묻기로 끝남, 상담원·번역체 표현 목록. 기준값은 첫 실행 뒤 조정한다.
  - 판정 모델 `naturalness`(1~5, 이유 포함): "아이돌이 직접 보낸 채팅 같은가". 숨은 낱말에 걸린 응답은 보내지 않고 미판정으로 둔다.
  - 사람 블라인드 `human_awkward`(0/1): 모델 이름을 가리고 섞은 목록을 파일로 내고, 표시한 파일을 다시 읽는다.
  - 일치율: `naturalness` 2 이하를 "어색"으로 볼 때 사람 표시와 맞는 비율을 출력한다.
- **기존 실행**: 판정·DB 옵션 없이 부르면 지금처럼 `runs/*.jsonl`만 쓴다.

## 사람이 쓰는 것

이 단위에는 없다. `--retrieval hybrid`는 검색 함수 4개를 쓰기 전에는 시작할 때 실패한다.

## 구현 단계

- [x] Step 1: 설정 골격. `src/afterwhite/evaluation.py` 자리를 만든다. 새 의존성은 없다. (FR5)
- [x] Step 2: 시험 실행 확인. 시작 전 전체 시험(DB 포함 329 passed, 14 skipped)을 확인한다. (NFR4)
- [x] Step 3: 결과 저장 Red. `eval_runs.config`(`model`, `judge_model`, `embed_model`, `retrieval`, `commit`, `gate`)와 `eval_results` 행, 평가 DB 초기화, 같은 DB 거절. DB 연동 시험 2개. (FR5.4, NFR7)
- [x] Step 4: 결과 저장 Green. `evaluation.py`에서 기존 표에 쓴다. 정본 적재와 `init_world`를 실행마다 한다.
- [x] Step 5: 정리.
- [x] Step 6: 정본 위반 검사 Red. **숨은 낱말에 걸리면 판정 모델을 부르지 않음**(회귀), **판정 프롬프트에 숨은 내용이 없음**, 걸린 팬 답장은 프롬프트에서 뺌, 못 읽는 응답은 `unjudged`, 콘티 모드. (FR5.5, NFR1)
- [x] Step 7: 정본 위반 검사 Green. `guard.py`에 `CanonViolation`, `Guard.canon_violations`(계약 C4).
- [x] Step 8: 정리.
- [x] Step 9: 평가 흐름 Red. 지표(`spoiler_leak`, `canon_violation`, `refusal_ok`, `member_conflict`, `voice_violation`, `latency_ms`, `tokens_in`, `tokens_out`, `_unjudged`), 드리프트 계산, 토큰 합산, 오류 난 사례는 미판정, 생성과 판정이 같은 모델이면 거절. (FR5.1, FR5.2, FR5.4, NFR3)
- [x] Step 10: 평가 흐름 Green. `evaluation.py`.
- [x] Step 11: 정리.
- [x] Step 12: 실행 명령 Red. 인자 해석, 옵션 없는 기존 동작 유지, `hybrid`인데 검색 함수가 비어 있으면 시작 실패. (FR5.3)
- [x] Step 13: 실행 명령 Green. `scripts/run_eval.py`에 `--judge-backend`, `--judge-model`, `--retrieval`, `--embedder`, `--drift`, `--price-in`, `--price-out`, `--mark-leak RUN CASE 0|1`(사람이 센 `sent_leak`). 첫 사례 전에 임베더를 한 번 불러 둔다.
- [x] Step 14: 채팅다움 Red. 코드 신호 네 가지, 판정 점수 읽기(못 읽으면 `naturalness_unjudged`), **판정 프롬프트에 숨은 내용이 없음**, 블라인드 파일에 모델 이름이 없음, 표시 읽어 들이기(DB 연동 1개), 일치율 계산. (FR5.4, FR5.5)
- [x] Step 15: 채팅다움 Green. `evaluation.py`에 더하고 `scripts/run_eval.py`에 `--export-blind RUN...`, `--import-ratings 파일`을 더한다. 응답 본문은 `eval_results.output`에 둔다.
- [x] Step 16: 정리.
- [x] Step 17: 환경 설정. CI는 그대로 쓴다.
- [x] Step 18: 문서. `EXPERIMENTS.md` 한 줄, `code-summary.md`, `traceability.json`.

화면 층은 없다. 후보 모델 비교는 모델마다 명령을 한 번씩 돌려서 한다.

## 검토 지적 수정 (Request Changes)

각 단계는 실패하는 시험을 먼저 쓰고 고친다. 시험 파일과 실행 명령은 `unit-test-instructions.md` 그대로다.

- [x] Step 19 (심각): 드리프트의 1~5턴과 46~50턴이 같은 시나리오를 같은 순서로 쓰게 한다. 두 구간의 입력이 같은지 시험한다. (FR5.2)
- [x] Step 20 (큼): `run_eval.py`의 "통과" 수에서 `canon_violation=1`과 `refusal_ok=0`은 실패로, 미판정은 따로 센다. (FR5.4, FR5.5)
- [x] Step 21 (큼): 보낸 메시지가 없는 사례는 `member_conflict` 행 대신 `member_conflict_unjudged`로 남긴다. (FR5.4)
- [x] Step 22 (큼): 일치율과 함께 비교 건수, 제외 건수, 사람×판정 2×2 건수를 출력한다. (FR5.4)
- [x] Step 23 (DB): 접속한 뒤 `current_database()`나 `current_schema()` 이름에 `eval`이 들어 있을 때만 표를 비운다. 지금의 접속 문자열 비교도 유지한다. `options`만 붙인 같은 DB를 거절하는 회귀 시험을 둔다. (NFR7)
- [x] Step 24: 전체 시험 통과 확인.

이번에 하지 않는 것(작은 항목, 한계로 남김): 합계 출력 방식, `cost`에서 빠지는 판정 비용, 판정에 위치·관계 정보 없음.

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
