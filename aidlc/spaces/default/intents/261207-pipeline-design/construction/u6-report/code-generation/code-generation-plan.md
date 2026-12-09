# 코드 생성 계획: u6-report (bolt 7, 마감 12/23)

## Summary

- Builds: 평가 결과 표(누설률, 거절 정확도, 모순률, 지연, 토큰·비용), 평가에 방송 게이트 연결, README 정리
- Touches: 새 `src/afterwhite/report.py`, `scripts/report.py`, `tests/test_report.py`, `evaluation.py`, `run_eval.py`, `measure_broadcast.py`, `README.md`, `EXPERIMENTS.md`
- Tests: 약 9개 (DB 1), 가짜 모델만 사용

## 정한 것 (바꾸려면 승인 전에 말해 주세요)

- **표의 출처**: 평가 DB(`eval_runs`, `eval_results`)를 읽기만 한다. 화면에 출력하고 `--out 파일`로 저장한다.
- **숫자를 부풀리지 않음**: 미판정 건수를 함께 적는다. 누설 미판정이나 안 읽은 응답이 있으면 "누설 0"이라고 쓰지 않는다. 기록이 없는 칸은 `-`.
- **평가의 게이트**: `run_eval.py`가 방송과 같은 `check_message`를 쓴다. 결과에 `gate`를 `keyword`(`leak_hits` 전) 또는 `full`로 남긴다. 검사 모델은 평가에 넣지 않는다.
- **방송 지연(NFR2)**: `measure_broadcast.py`의 출력이 그대로 근거다. 표에 합치지 않는다.
- **README**: 설계 문서(구조도, 결정 기록, `beauty_selection` 재사용 비교표)와 실행 명령을 연결한다. 지금 설계와 다른 두 곳을 고친다. "제작 에이전트가 비공개 복선까지 본다"(ADR-010과 반대)와 지난 "다음 단계" 목록.
- **EXPERIMENTS.md**: 표 위에 짧은 요약을 붙이고 한 줄을 더한다. 기존 줄은 고치지 않는다.

## 사람이 해야 하는 것

실제 숫자는 API 키로 평가·측정을 직접 돌려야 나온다(비용 발생). 이 단위는 표를 만드는 도구까지다.

## 구현 단계

- [x] Step 1: 설정과 시험 실행 확인. `unit-test-instructions.md`의 명령으로 기존 시험이 통과하는지 본다. (NFR4)
- [x] Step 2: 집계 Red. 모델별 누설률·거절 정확도·모순률·지연 p50/p95·토큰·비용, 미판정 건수, 누설 0 표기 규칙, 빈 결과, 설정(모델·임베딩·검색·커밋·게이트) 표시. (FR5.4, NFR1, NFR3, NFR7)
- [x] Step 3: 집계 Green. `report.py`. `percentiles`는 `measure_broadcast.py`에서 옮겨 같이 쓴다.
- [x] Step 4: 읽기와 스크립트 Red·Green. DB에서 읽는 `scripts/report.py` (DB 시험 1). (FR5.4)
- [x] Step 5: 게이트 연결 Red·Green. `run_case`·드리프트가 `check_message`를 쓰고 `gate` 값을 남긴다. (NFR1, NFR7)
- [x] Step 6: 정리.
- [x] Step 7: 문서. `README.md`, `EXPERIMENTS.md`, `code-summary.md`, `traceability.json`. (FR7.1, FR7.2)
- [x] Step 8: 전체 시험 통과 확인(DB 포함).

화면 층은 없다.

## 검토 지적 수정 (Request Changes)

각 단계는 실패하는 시험을 먼저 쓰고 고친다. 근거는 `reviews/review-01.md`.

- [x] Step 9 (큼, R-01): 게이트가 `full`이 아니면 누설 칸 자체에 `낱말 대조만`을 붙인다. (NFR1)
- [x] Step 10 (큼, R-02): `measure_broadcast.py`의 `first_message` 줄에 첫 답장 전체 건수와 못 보낸 건수를 적고, 못 보낸 것이 있으면 목표와 바로 비교하지 말라고 표시한다. (NFR2)
- [x] Step 11 (작음, R-03·R-04): 검색 실패로 뺀 사례의 누설·미판정을 칸에 덧붙인다. 의미 대조를 실제로 한 때만 `gate`를 `full`로 적는다. (NFR1, NFR7)
- [x] Step 12 (작음, R-05·R-06): 드리프트 턴은 누설 집계에 없다고 주석에 적는다. 설정에 예정 사례 수를 남겨 `3/20`처럼 보이고, 비용 기록이 없는 사례 수를 총비용에 적는다. (FR5.4, NFR3)
- [x] Step 13 (작음, R-07): `README.md`의 "페르소나 챗봇" 설명을 버블형 방송으로 바꾼다. 전체 시험(DB 포함) 통과 확인.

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
