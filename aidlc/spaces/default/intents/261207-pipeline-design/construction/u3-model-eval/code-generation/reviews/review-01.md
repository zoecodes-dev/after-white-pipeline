## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T21:10:53Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | src/afterwhite/evaluation.py > run_drift, drift_value | 드리프트 값이 긴 대화의 영향이 아니라 시나리오 차이를 잽니다. 시나리오 10개를 `turn % 10`으로 돌리므로 1~5턴은 love_01~05, 46~50턴은 love_06~10입니다(실행으로 확인). 예를 들어 반말을 요구하는 love_04는 처음 구간에만 있어, 안주의 값은 말투가 그대로여도 "나아짐"으로 나올 수 있습니다. 그대로 표에 실으면 잘못된 수치가 됩니다. | 46~50턴이 1~5턴과 같은 답장과 context를 같은 순서로 쓰게 합니다(구간 정의와 지표 이름은 그대로). 두 구간의 사례 id가 같은지 보는 시험을 더합니다. | New |
| R-02 | Major | scripts/run_eval.py > main, `ok` 계산과 "N/10 통과" 출력 | 판정 모델을 켜도 "통과"와 jsonl의 `pass`는 낱말 대조와 말투 검사만 봅니다. `canon_violation=1`, `refusal_ok=0`, 판정 못 한 사례도 "통과"로 세고 출력합니다. FR5.5에서 정본 위반은 통과를 막는 게이트입니다. | 지표를 재는 실행에서는 `canon_violation=1`과 `refusal_ok=0`을 실패로 세고, `_unjudged`가 있는 사례는 통과에서 빼 "미판정"으로 따로 셉니다. 옵션 없는 기존 동작은 그대로 둡니다. | New |
| R-03 | Major | src/afterwhite/evaluation.py > run_case, `member_conflict` | 첫 메시지부터 차단되어 보낸 것이 없는 사례도 `member_conflict=0` 행이 생깁니다. `error`가 없어 `remember([])`가 호출되고 0을 돌려주기 때문입니다. 확인할 응답이 없는데 "모순 없음"으로 분모에 들어가, 많이 차단되는 모델일수록 모순률이 낮게 나옵니다. | `result.sent`가 비어 있으면 `remember`를 부르지 않고 행을 만들지 않거나 `member_conflict_unjudged`로 남깁니다. 차단만 된 사례의 시험을 더합니다. | New |
| R-04 | Major | src/afterwhite/evaluation.py > agreement, import_ratings; scripts/run_eval.py > record | 일치율이 백분율 하나로만 나옵니다. 몇 건을 비교했는지, 판정 점수가 없어 빠진 표시가 몇 건인지 보이지 않습니다. 어색한 응답이 드물면 판정 모델이 항상 "자연스러움"이라고 해도 일치율이 높게 나옵니다. | 비교 건수, 빠진 건수, 2×2 건수(사람 어색/아님 × 판정 어색/아님)를 함께 출력합니다. | New |
| R-05 | Minor | src/afterwhite/evaluation.py > check_eval_db | 비우기 전 같은 DB 확인이 쉽게 통과됩니다. 같은 접속 문자열에 `?options=-c statement_timeout=0`만 붙여도 다른 DB로 봅니다(실행으로 확인). `DATABASE_URL`이 그 셸에 없으면 비교 자체를 하지 않고, `PGHOST`, `PGDATABASE` 같은 환경 변수도 보지 않습니다. | 두 곳에 접속해 `current_database()`, 서버 주소와 포트, `current_schema()`를 비교합니다. 또는 평가 전용 표시(DB 이름에 `eval` 등)가 있을 때만 비웁니다. | New |
| R-06 | Minor | scripts/run_eval.py > main, 마지막 지표 출력 | 모든 지표를 "합"으로 냅니다. `drift`, `latency_ms`, `naturalness`의 합은 뜻이 없고, `--drift`를 주면 `tokens_*`와 `cost`에 사례 값과 50턴 합계가 섞입니다. 사용량을 모르는 사례가 빠진 것도 합계에서 드러나지 않습니다. | 지표별로 평균 또는 합을 맞게 내고, 사례와 드리프트를 나누며, 토큰·비용에는 "전체 중 몇 건"을 함께 적습니다. | New |
| R-07 | Minor | src/afterwhite/evaluation.py > _token_rows, run_case 판정 토큰 | `cost`는 생성(추출 포함) 몫뿐입니다. 판정 비용이 빠지고 차단된 응답은 토큰이 없어, NFR3의 실행별 추정 비용이 실제보다 작게 나옵니다. | 판정 단가를 받아 `judge_cost`를 남기거나, 출력과 보고서에 "생성 비용만, 판정·차단분 제외"라고 적습니다. | New |
| R-08 | Minor | src/afterwhite/guard.py > Guard.canon_violations 판정 프롬프트 | 판정 모델은 공개 사실과 멤버 이름만 받습니다. 생성 카드에 있는 지금 있는 곳과 관계는 받지 않아, 카드대로 말한 응답이 "지어낸 설정"으로 걸려 `canon_violation`이 부풀 수 있습니다(실제 모델로는 확인하지 않음). | 같은 공개 시점의 위치 문장과 공개 가능한 관계를 판정 프롬프트에 더하거나, 첫 실행에서 위반 사유를 사람이 확인한 뒤 수치를 씁니다. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `pytest -q tests/test_evaluation.py tests/test_guard.py` (DB 포함) | 122 passed | 단위 시험 통과. 위 지적은 시험이 보지 않는 경우입니다. |
| `pytest -q` (DB 포함) | 396 passed, 14 skipped | code-summary의 기록과 같습니다. |
| 드리프트 구간 대조, `check_eval_db` 확인 | 두 구간의 사례가 겹치지 않음, `options`만 다른 URL이 통과됨 | Critical 항목과 DB 확인 항목의 근거입니다. |

### Summary

숨은 내용이나 제작 전용 정보가 판정·생성 프롬프트에 들어가는 경로와, 블라인드 파일에 모델 이름이 실리는 경로는 낱말 대조 범위에서 찾지 못했습니다. 다만 드리프트 수치는 시나리오 차이와 섞여 있고 "통과" 수와 모순률도 실제보다 좋게 보일 수 있어, 실제 모델을 돌리기 전에 고치는 것이 좋습니다.
