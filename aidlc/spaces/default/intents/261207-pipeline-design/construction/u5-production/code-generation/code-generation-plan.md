# 코드 생성 계획: u5-production (bolt 6, 마감 12/22)

## Summary

- Builds: 2단계(집착) 콘티 초안, 정본 위반 검사, 재작성 루프(LangGraph), 실행 스크립트
- Touches: 새 `src/afterwhite/production.py`, `scripts/draft_conti.py`, `tests/test_production.py`, `pyproject.toml`(`production` extra), CI
- Tests: 약 8개, 가짜 모델만 사용

## 정한 것 (바꾸려면 승인 전에 말해 주세요)

- **프롬프트에 넣는 정본**: 허용 목록 셋뿐이다(ADR-010). 공개 시점이 있는 정본 사실 문장, 멤버 이름, 1·2단계 이름. 낱말 대조에 걸리는 문장은 뺀다.
- **입력**: `--member`로 중심 멤버만 고를 수 있다. 자유 입력(브리프)은 받지 않는다.
- **재작성**: 최대 2회(초안 포함 3번). 이전 초안과 걸린 낱말은 주지 않고 위반 종류만 알려 준다.
- **통과 못 함**: 마지막 초안을 위반 종류와 함께 파일에 남기고 종료 코드 1.
- **결과물**: `runs/conti-<시각>.md`. 팬 방송 경로에 연결하지 않는다.
- **백엔드**: 본인이 돌리는 스크립트라 CLI 백엔드도 고를 수 있다.
- **새 의존성**: `langgraph`(ADR-002에서 승인한 선택 extra). `.venv`에 설치한다.

## 한계

검사는 초안이 숨은 내용을 언급했는지와 공개 설정과 어긋나는지만 본다. 제작 전용 규칙(복선, 금지 사항)을 지켰는지는 사람이 확인한다. `leak_hits`를 쓰기 전에는 대조가 낱말 수준이다.

## 구현 단계

- [x] Step 1: 설정. `pyproject.toml`에 `production` extra, 설치, `production.py` 자리. (FR6.1)
- [x] Step 2: 시험 실행 확인. `unit-test-instructions.md`의 명령으로 기존 시험이 통과하는지 본다. (NFR4)
- [x] Step 3: 흐름 Red. 허용 목록, 통과하면 1번에 끝남, 위반이면 재작성, 상한 2회, 숨은 낱말이 있는 초안은 판정 모델에 안 감, **모든 프롬프트(초안·재작성·판정)에 숨은 문장·제작 전용 낱말 없음**, 재작성 프롬프트에 이전 초안·걸린 낱말 없음, 판정 못 읽으면 통과 아님. (FR6.1, NFR1)
- [x] Step 4: 흐름 Green. `production.py`: 프롬프트 조립, `StateGraph`(초안 → 검사 → 재작성), `Guard.canon_violations` 콘티 모드(계약 C4).
- [x] Step 5: 분리 Red. 방송 경로(`server`, `broadcast`, `replies`)를 import해도 `production`과 `langgraph`가 올라오지 않는다. (FR6.2)
- [x] Step 6: 스크립트와 정리. `scripts/draft_conti.py`.
- [x] Step 7: 환경 설정. CI에 `production` extra를 설치한다.
- [x] Step 8: 전체 시험 통과, `EXPERIMENTS.md` 한 줄, `code-summary.md`, `traceability.json`.

DB, HTTP, 화면 층은 이 단위에 없다.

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
