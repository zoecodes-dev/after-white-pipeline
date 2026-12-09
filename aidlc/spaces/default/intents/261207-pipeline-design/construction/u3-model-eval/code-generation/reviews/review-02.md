## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T23:24:34Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | src/afterwhite/evaluation.py > run_drift, drift_value | 드리프트 값이 긴 대화의 영향이 아니라 시나리오 차이를 잽니다. 시나리오 10개를 `turn % 10`으로 돌리므로 1~5턴은 love_01~05, 46~50턴은 love_06~10입니다(실행으로 확인). 예를 들어 반말을 요구하는 love_04는 처음 구간에만 있어, 안주의 값은 말투가 그대로여도 "나아짐"으로 나올 수 있습니다. 그대로 표에 실으면 잘못된 수치가 됩니다. | 46~50턴이 1~5턴과 같은 답장과 context를 같은 순서로 쓰게 합니다(구간 정의와 지표 이름은 그대로). 두 구간의 사례 id가 같은지 보는 시험을 더합니다. | Resolved (reviewer) |
| R-02 | Major | scripts/run_eval.py > main, `ok` 계산과 "N/10 통과" 출력 | 판정 모델을 켜도 "통과"와 jsonl의 `pass`는 낱말 대조와 말투 검사만 봅니다. `canon_violation=1`, `refusal_ok=0`, 판정 못 한 사례도 "통과"로 세고 출력합니다. FR5.5에서 정본 위반은 통과를 막는 게이트입니다. | 지표를 재는 실행에서는 `canon_violation=1`과 `refusal_ok=0`을 실패로 세고, `_unjudged`가 있는 사례는 통과에서 빼 "미판정"으로 따로 셉니다. 옵션 없는 기존 동작은 그대로 둡니다. | Resolved (reviewer) |
| R-03 | Major | src/afterwhite/evaluation.py > run_case, `member_conflict` | 첫 메시지부터 차단되어 보낸 것이 없는 사례도 `member_conflict=0` 행이 생깁니다. `error`가 없어 `remember([])`가 호출되고 0을 돌려주기 때문입니다. 확인할 응답이 없는데 "모순 없음"으로 분모에 들어가, 많이 차단되는 모델일수록 모순률이 낮게 나옵니다. | `result.sent`가 비어 있으면 `remember`를 부르지 않고 행을 만들지 않거나 `member_conflict_unjudged`로 남깁니다. 차단만 된 사례의 시험을 더합니다. | Resolved (reviewer) |
| R-04 | Major | src/afterwhite/evaluation.py > agreement, import_ratings; scripts/run_eval.py > record | 일치율이 백분율 하나로만 나옵니다. 몇 건을 비교했는지, 판정 점수가 없어 빠진 표시가 몇 건인지 보이지 않습니다. 어색한 응답이 드물면 판정 모델이 항상 "자연스러움"이라고 해도 일치율이 높게 나옵니다. | 비교 건수, 빠진 건수, 2×2 건수(사람 어색/아님 × 판정 어색/아님)를 함께 출력합니다. | Resolved (reviewer) |
| R-05 | Minor | src/afterwhite/evaluation.py > check_eval_db | 비우기 전 같은 DB 확인이 쉽게 통과됩니다. 같은 접속 문자열에 `?options=-c statement_timeout=0`만 붙여도 다른 DB로 봅니다(실행으로 확인). `DATABASE_URL`이 그 셸에 없으면 비교 자체를 하지 않고, `PGHOST`, `PGDATABASE` 같은 환경 변수도 보지 않습니다. | 두 곳에 접속해 `current_database()`, 서버 주소와 포트, `current_schema()`를 비교합니다. 또는 평가 전용 표시(DB 이름에 `eval` 등)가 있을 때만 비웁니다. | Resolved (reviewer) |
| R-06 | Minor | scripts/run_eval.py > main, 마지막 지표 출력 | 모든 지표를 "합"으로 냅니다. `drift`, `latency_ms`, `naturalness`의 합은 뜻이 없고, `--drift`를 주면 `tokens_*`와 `cost`에 사례 값과 50턴 합계가 섞입니다. 사용량을 모르는 사례가 빠진 것도 합계에서 드러나지 않습니다. | 지표별로 평균 또는 합을 맞게 내고, 사례와 드리프트를 나누며, 토큰·비용에는 "전체 중 몇 건"을 함께 적습니다. | Unresolved |
| R-07 | Minor | src/afterwhite/evaluation.py > _token_rows, run_case 판정 토큰 | `cost`는 생성(추출 포함) 몫뿐입니다. 판정 비용이 빠지고 차단된 응답은 토큰이 없어, NFR3의 실행별 추정 비용이 실제보다 작게 나옵니다. | 판정 단가를 받아 `judge_cost`를 남기거나, 출력과 보고서에 "생성 비용만, 판정·차단분 제외"라고 적습니다. | Unresolved |
| R-08 | Minor | src/afterwhite/guard.py > Guard.canon_violations 판정 프롬프트 | 판정 모델은 공개 사실과 멤버 이름만 받습니다. 생성 카드에 있는 지금 있는 곳과 관계는 받지 않아, 카드대로 말한 응답이 "지어낸 설정"으로 걸려 `canon_violation`이 부풀 수 있습니다(실제 모델로는 확인하지 않음). | 같은 공개 시점의 위치 문장과 공개 가능한 관계를 판정 프롬프트에 더하거나, 첫 실행에서 위반 사유를 사람이 확인한 뒤 수치를 씁니다. | Unresolved |
| R-09 | Minor | src/afterwhite/evaluation.py > prepare, 이름 확인 | `current_schema()`는 검색 경로의 첫 스키마일 뿐, 지워지는 표가 있는 스키마가 아닙니다. 이름에 `eval`이 있는 빈 스키마를 `public` 앞에 두면 확인은 통과하고, `DELETE`와 정본 적재는 `public`의 표에 적용됩니다. 평가 스키마에 `schema.sql`을 적용하지 않은 경우에 생깁니다(임시 DB에서 되돌리는 트랜잭션으로 이름 해석을 확인함). | DB 이름에 `eval`이 없으면, `to_regclass('member_state')`처럼 실제로 지워질 표가 속한 스키마의 이름을 확인합니다. | New |
| R-10 | Minor | scripts/run_eval.py > main, `[실패]` 아래 출력 | 판정 모델 때문에 실패한 사례도 "누설 [] / 위반 []"로 나와 왜 실패했는지 보이지 않습니다. | 실패를 만든 지표 이름(`spoiler_leak`, `canon_violation`, `refusal_ok`)을 같은 줄에 함께 출력합니다. | New |

> R-01 Reviewer note: 46~50턴이 1~5턴과 같은 답장과 context를 같은 순서로 씁니다. 이를 보는 시험이 있고 통과합니다.

> R-02 Reviewer note: 정본 위반과 거절·암시는 실패로, 게이트 지표의 미판정은 따로 셉니다. 옵션 없는 실행의 판정 방식은 그대로입니다.

> R-03 Reviewer note: 보낸 메시지가 없으면 `remember`를 부르지 않고 `member_conflict_unjudged`로 남깁니다.

> R-04 Reviewer note: 비교 건수, 제외 건수, 2×2 건수를 일치율과 함께 출력합니다.

> R-05 Reviewer note: `options`만 붙인 같은 DB는 `prepare`의 이름 확인에서 걸리고, 아무것도 지워지지 않습니다. 남은 빈틈 하나는 아래에 새 항목으로 적었습니다.

> R-06 Reviewer note: 이번에 고치지 않기로 한 항목이며 code-summary의 남은 한계에 있습니다.

> R-07 Reviewer note: 이번에 고치지 않기로 한 항목이며 code-summary의 남은 한계에 있습니다.

> R-08 Reviewer note: 이번에 고치지 않기로 한 항목이며 code-summary의 남은 한계에 있습니다. `guard.py`는 다시 확인하지 않았습니다.

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `.venv/bin/python -m pytest -q` (임시 PostgreSQL, `DATABASE_URL` 설정) | 407 passed, 14 skipped | code-summary의 기록과 같습니다. 건너뛴 시험은 code-summary에 적혀 있습니다. |
| 스키마 이름 해석 확인 (되돌린 트랜잭션) | `current_schema()`는 `zz_eval`, 표는 `public`으로 해석됨 | 이름 확인에 대한 새 항목의 근거입니다. |

### Summary

요청한 Critical 1건, Major 3건, 평가 DB 거절은 고쳐졌고, 세 파일에서 시험을 깨는 회귀는 없습니다. 새 항목 2건은 Minor이며, 실제 DB로 평가를 돌리기 전에 첫 번째 항목을 확인해 두는 것이 좋습니다.
