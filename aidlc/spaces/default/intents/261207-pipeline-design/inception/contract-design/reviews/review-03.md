## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Iteration:** 1
**Date:** 2026-12-08T02:49:15Z
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `recall`/`remember`/`check_message`, C4 `canon_violations` | 네 함수가 필요한 것을 받을 길이 없다. `check_message`는 지금의 `spoiler_hits`를 감싼다고 했지만 `spoiler_hits(message, canon, published_seq, member_id)`에 필요한 `canon`이 인자에 없고, C7 `leak_hits`가 요구하는 `canon, spec, embedder`도 넘길 수 없다. `recall`/`remember`에는 DB 연결, 임베더, 요약·claim 추출 백엔드, `spec`(세계 상태 위치 계산)이 없다. `canon_violations`에도 `canon`이 없다. 기존 코드는 전부 인자로 주입하며 전역 상태가 없어, 개발자가 방식을 지어내야 한다. | 의존 객체를 인자로 넣거나, 생성자에서 받는 객체(예: Memory, Guard)로 계약을 다시 쓴다. | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `react`/`system_card`, C3 `Recall` | 지금 `react`는 생성이 끝난 뒤에야 `ReactionResult`를 돌려주고, 안에서 `spoiler_hits`를 직접 부른다. 계약에는 통과한 메시지를 하나씩 내보내는 방법(콜백 또는 비동기 제너레이터), `check_message`를 끼우는 자리, 토큰 사용량을 받는 자리가 없다. `Recall` 결과를 `system_card`나 프롬프트에 넣는 인자도 없다. 이대로면 메시지 단위 방송과 팬 기억 반영을 만들 수 없고, U3과 U4가 `react`를 서로 다르게 고치게 된다. | `react`의 최종 서명(기억, 게이트, 메시지 전달, 사용량, 1회 재생성의 위치)과 기억이 들어가는 카드·프롬프트 칸을 정하고, 어느 단위가 바꾸는지 적는다. | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `system_card(facts=...)`와 C7 검색 `WHERE` | `facts`를 주면 카드는 받은 문장을 그대로 넣는다. 공개 범위를 거르는 곳은 DB 사본의 SQL뿐이다. seed에서 어떤 사실의 공개 시점을 늦추거나 제작 전용으로 바꾸고 다시 적재하지 않으면(ADR-011), 그 문장이 프롬프트에 들어간다. 기존 `test_prompt_never_contains_hidden_facts`는 `facts=None` 경로만 보므로 잡지 못한다. | 검색 결과를 메모리의 `canon.visible_facts(FAN, published_seq)`에서 `excluded_by_limits`를 뺀 집합과 교집합한 뒤 카드에 넣는다고 계약에 적고, 숨은 문장을 돌려주는 가짜 `FactSource` 시험을 요구한다. | Resolved (reviewer) |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C4 `canon_violations` | `hidden` 판정을 어떤 코드가 하는지 없다. 사람이 쓰는 `leak_hits`(C7)는 U4 몫이고 U3은 U4에 의존하지 않는다. 그대로 두면 U3에서 스포일러 검사를 AI가 새로 쓰게 되어 "스포일러 검사는 사람이 먼저 쓴다" 규칙과 어긋난다. `member_id`도 없어 이 멤버가 모르는 사실(지식 한계) 누설은 평가에서 잡히지 않는다. | `hidden`이 부를 함수를 지정한다(U4 전에는 `spoiler_hits`, 이후 `leak_hits`). 방송 모드에는 `member_id`를 받는다. 새 대조 로직이 필요하면 C7에 올린다. | Resolved (reviewer) |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `eval_results.metric` | `schema.sql`의 `eval_results.value`는 `REAL NOT NULL`인데 지표별 값의 뜻(0/1 방향, 단위, `case_id` 규칙)이 없다. C4의 `unjudged`와 C3의 토큰 "알 수 없음"을 적을 방법도 없어, U6이 미판정을 위반 0건(통과)으로 셀 수 있다. | 지표별 값 정의를 표로 적고, 미판정과 알 수 없음의 표현(별도 지표 행 또는 행 생략과 분모 규칙)을 정한다. | Resolved (reviewer) |
| R-06 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `broadcast_runs.stage_ms` | NFR6은 검색, 생성, 검사, 전송 시간을 요구하지만 `stage_ms`에는 생성, 검사, 전송이 없다. `first_message`의 시작점(NFR2는 답장 선택 시점)도 없다. 일부를 보낸 뒤 차단되거나 시간 초과된 경우의 `status`도 정해지지 않아 U6의 지연·차단 집계가 달라진다. | `stage_ms` 키를 NFR6에 맞추고, 시간의 시작점과 `status` 우선순위를 적는다. | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C6 서버 설정 | API 백엔드 세 종류는 모두 `model`이 필수인데 생성 모델과 답장 선택용 작은 모델 설정이 없다. Q1에서 고른 FastAPI + uvicorn도 계약 요약에 없다. FastAPI는 기본으로 모르는 필드를 무시하므로 `additionalProperties: false`에는 별도 설정이 필요하다. | 모델 설정 이름을 추가하고, FastAPI 선택과 `extra="forbid"`를 적는다. | Resolved (reviewer) |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `Backend.stream(on_usage)` | `react`가 `on_usage`를 넘기면 서명이 `(system, prompt)`인 CLI 백엔드 넷, `FakeBackend`, `RecordingBackend`는 `TypeError`가 난다. "부르지 않아도 된다"만으로는 인자를 받아야 하는지 알 수 없다. | 모든 구현이 `on_usage=None`을 받아야 한다고 적는다. | Resolved (reviewer) |
| R-09 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `check_message`와 C7 `leak_hits` | 계약은 "예외면 차단"이고 `unit-of-work`는 손코딩이 비어 있으면 지금의 `spoiler_hits`로 돈다고 한다. `leak_hits`가 `NotImplementedError`인 동안 모든 메시지가 차단된다. | 손코딩 전에 U4의 `check_message`가 어떤 경로를 쓰는지 명시한다. | Resolved (reviewer) |
| R-10 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `react` 반환값 `ReactionResult` | 인자는 늘었지만 반환 자료형은 정해지지 않았다. 지금 `ReactionResult`(src/afterwhite/broadcast.py)에는 `sent`, `blocked`, `violations`, `first_message_ms`, `total_ms`뿐이다. "검색 실패를 결과에 기록한다"는 필드가 없다. C5 `stage_ms`의 `search`, `generate`, `check`, `send`는 `react` 안에서만 잴 수 있는데 돌려줄 자리가 없다. 시간 초과나 백엔드·`on_message` 오류 때 예외를 던지는지, 이미 보낸 메시지를 담아 돌려주는지도 없다. 검색 실패가 안 보이면 U3의 검색 비교에서 사실 없이 만든 실행이 `hybrid`로 집계된다. | `ReactionResult`의 새 필드(검색 실패, 단계별 시간, 시간 초과·오류)와 기본값, 실패 때 예외인지 반환인지를 적는다. `facts=None`은 전부 넣기, `[]`는 사실 없음이라는 구분도 함께 적는다. | Resolved (reviewer) |
| R-11 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `spoiler_leak`, `canon_violation` | 게이트가 막기 전의 생성 결과를 재는지, 실제로 보낸 메시지를 재는지 없다. `react`는 걸린 메시지를 `sent`에서 빼므로, 보낸 것만 같은 `hidden_hits`로 다시 재면 누설률은 항상 0에 가깝다. 지금 scripts/run_eval.py는 차단된 것도 누설로 센다. 두 해석은 U6 표의 숫자와 뜻이 다르다. | 지표마다 대상(생성 원문 또는 보낸 메시지)을 정한다. 둘 다 필요하면 지표를 나눈다(예: 모델 누설률, 전송 누설률). | Resolved (reviewer) |
| R-12 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C4 `canon_violations`의 `judge` 호출 | `hidden`에 걸린 글도 모순 판정 모델에 보내는지 막는 말이 없다. 콘티 초안이나 차단 전 응답에 제작 전용 내용이 있으면 그대로 판정 프롬프트에 들어간다. `components.md`의 Guard는 "차단된 문장과 걸린 핵심어는 어떤 프롬프트에도 다시 넣지 않는다"고 했고, `CLAUDE.md`도 같은 금지다. U5의 재작성에 이전 초안을 넣는 경우도 같다. | `hidden_hits`가 하나라도 나오면 판정 모델을 부르지 않고 `hidden`만 돌려준다고 적는다. 그 글은 재작성 프롬프트에도 넣지 않는다고 적고, 기록용 가짜 백엔드 시험을 요구한다. | Resolved (reviewer) |
| R-13 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `Memory.remember` 반환값과 C5 `member_conflict` | `remember`는 새 모순 수를 `int`로만 돌려주고 실패해도 방송을 멈추지 않는다. claim 추출 모델이 실패하거나 응답을 못 읽으면 0이 되기 쉽고, U3은 이를 "모순 없음"으로 기록한다. C5의 "판정 못 했으면 행을 만들지 않는다"를 지킬 방법이 없다. | 추출 실패를 구분해 돌려준다(예: `int \| None`, `None`이면 `member_conflict_unjudged`). 저장 실패와 추출 실패 때의 동작을 각각 적는다. | Resolved (reviewer) |
| R-14 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `react(recall=...)`와 `source` | `recall`은 값으로 받고 검색은 `react` 안에서 하므로, 호출자가 회상을 끝낸 뒤 검색이 시작된다. `components.md`의 "검색과 기억 회상을 병렬로"와 어긋나고 첫 메시지 지연이 늘어난다. | `recall`을 대기 가능한 값으로 받아 `react`가 검색과 함께 기다리게 하거나, 순차로 바꾼다고 적고 근거를 남긴다. | Resolved (reviewer) |
| R-15 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `remember`와 `check_message` | 설계 결정(ADR-007)은 이름·학교·사는 곳을 저장 전에 거른다고 했다. 그런데 U2의 `check_message`는 `hidden_hits`만 보고 개인 정보 패턴은 U4에서 더한다. U2가 팬 기억을 저장할 때 무엇으로 거르는지 없다. | 개인 정보 거르기 함수를 U2에서 만들고 U4의 게이트가 같이 쓴다고 적는다. | Resolved (reviewer) |
| R-16 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `broadcast_runs` | `components.md`는 보낸 메시지가 생성 한 번(BroadcastRun)에 속한다고 했지만 `broadcasts`에 `run_id`를 더하는 변경이 없다. 아무것도 생성되지 않아 보낸 것도 막힌 것도 없는 경우의 `status`도 없다. | `broadcasts.run_id` 추가 여부를 적고, 빈 생성의 `status`를 정한다(예: `error`). | Resolved (reviewer) |
| R-17 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `sent_leak` | 읽지 않은 응답은 행도 `_unjudged`도 없고 분모는 있는 행뿐이다. 일부만 읽거나 하나도 읽지 않아도 합이 0이라 U6이 "전송 누설 0"이라고 쓸 수 있다. | 표에 "읽은 응답 수 / 전체 전송 응답 수"를 함께 내고, 전부 읽었을 때만 0이라고 쓴다고 적는다. | New |
| R-18 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `spoiler_leak` | U4 뒤의 `blocked`에는 비밀 암시와 개인 정보 차단도 섞인다. 지금 `scripts/run_eval.py`처럼 차단된 것을 모두 누설로 세면 누설률이 부풀려진다. | 누설 여부는 `blocked` 유무가 아니라 `sent`와 `blocked` 글에 `hidden_hits`를 적용해 정한다고 적는다. | New |
| R-19 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `broadcast_runs.status` | 첫 조각 시간 초과는 보낸 것도 막힌 것도 없다. "그러면 `error` (error=empty)" 규칙과 `timeout` 상태가 겹치고, `error`가 우선이라 시간 초과가 `error`로 세질 수 있다. | `empty`는 시간 초과도 예외도 없이 생성이 비었을 때만이라고 적는다. | New |
| R-20 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `error`·`timed_out` 처리와 C1 `ReactionResult` | `error`와 `timed_out`은 U4가 더한다. U3은 U4와 따로 진행하며, 그전의 `react`는 예외를 던진다. U3 평가가 이 실행을 어떻게 남기는지 없다. | U3 평가는 `react`의 예외도 잡아 `_unjudged`로 남기고, 두 필드가 생기면 함께 본다고 적는다. | New |

> R-10 Reviewer note: `ReactionResult` 새 필드와 기본값, 실패 때 예외 대신 반환, `facts=None`과 `[]` 구분이 C1에 있다.

> R-11 Reviewer note: `spoiler_leak`은 생성 원문, `sent_leak`은 사람이 읽은 전송 메시지로 나뉘었다. 남은 집계 규칙은 새 항목으로 올렸다.

> R-12 Reviewer note: `hidden_hits`에 걸리면 판정 모델을 부르지 않고, 재작성에도 그 글을 넣지 않으며, 가짜 백엔드 시험을 요구한다.

> R-13 Reviewer note: `remember`가 `int \| None`을 돌려주고, 추출 실패와 저장 실패의 동작이 각각 있다.

> R-14 Reviewer note: `recall`을 대기 가능한 값으로 받아 검색과 함께 기다린다.

> R-15 Reviewer note: `personal_info_hits`를 U2에서 만들고 U4 게이트가 같이 쓴다.

> R-16 Reviewer note: `broadcasts.run_id`를 더했고 빈 생성은 `error`다.

### Summary

이전 지적 R-10~R-16은 모두 반영됐다. 남은 4건은 결과 집계 규칙의 작은 빈틈이며 코드 생성 때 정리할 수 있다. 설계 문서 검토라서 시험은 실행하지 않았다.
