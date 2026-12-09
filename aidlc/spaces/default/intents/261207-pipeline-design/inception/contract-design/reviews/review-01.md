## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Iteration:** 1
**Date:** 2026-12-08T02:19:17Z
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `recall`/`remember`/`check_message`, C4 `canon_violations` | 네 함수가 필요한 것을 받을 길이 없다. `check_message`는 지금의 `spoiler_hits`를 감싼다고 했지만 `spoiler_hits(message, canon, published_seq, member_id)`에 필요한 `canon`이 인자에 없고, C7 `leak_hits`가 요구하는 `canon, spec, embedder`도 넘길 수 없다. `recall`/`remember`에는 DB 연결, 임베더, 요약·claim 추출 백엔드, `spec`(세계 상태 위치 계산)이 없다. `canon_violations`에도 `canon`이 없다. 기존 코드는 전부 인자로 주입하며 전역 상태가 없어, 개발자가 방식을 지어내야 한다. | 의존 객체를 인자로 넣거나, 생성자에서 받는 객체(예: Memory, Guard)로 계약을 다시 쓴다. | New |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `react`/`system_card`, C3 `Recall` | 지금 `react`는 생성이 끝난 뒤에야 `ReactionResult`를 돌려주고, 안에서 `spoiler_hits`를 직접 부른다. 계약에는 통과한 메시지를 하나씩 내보내는 방법(콜백 또는 비동기 제너레이터), `check_message`를 끼우는 자리, 토큰 사용량을 받는 자리가 없다. `Recall` 결과를 `system_card`나 프롬프트에 넣는 인자도 없다. 이대로면 메시지 단위 방송과 팬 기억 반영을 만들 수 없고, U3과 U4가 `react`를 서로 다르게 고치게 된다. | `react`의 최종 서명(기억, 게이트, 메시지 전달, 사용량, 1회 재생성의 위치)과 기억이 들어가는 카드·프롬프트 칸을 정하고, 어느 단위가 바꾸는지 적는다. | New |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C1 `system_card(facts=...)`와 C7 검색 `WHERE` | `facts`를 주면 카드는 받은 문장을 그대로 넣는다. 공개 범위를 거르는 곳은 DB 사본의 SQL뿐이다. seed에서 어떤 사실의 공개 시점을 늦추거나 제작 전용으로 바꾸고 다시 적재하지 않으면(ADR-011), 그 문장이 프롬프트에 들어간다. 기존 `test_prompt_never_contains_hidden_facts`는 `facts=None` 경로만 보므로 잡지 못한다. | 검색 결과를 메모리의 `canon.visible_facts(FAN, published_seq)`에서 `excluded_by_limits`를 뺀 집합과 교집합한 뒤 카드에 넣는다고 계약에 적고, 숨은 문장을 돌려주는 가짜 `FactSource` 시험을 요구한다. | New |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C4 `canon_violations` | `hidden` 판정을 어떤 코드가 하는지 없다. 사람이 쓰는 `leak_hits`(C7)는 U4 몫이고 U3은 U4에 의존하지 않는다. 그대로 두면 U3에서 스포일러 검사를 AI가 새로 쓰게 되어 "스포일러 검사는 사람이 먼저 쓴다" 규칙과 어긋난다. `member_id`도 없어 이 멤버가 모르는 사실(지식 한계) 누설은 평가에서 잡히지 않는다. | `hidden`이 부를 함수를 지정한다(U4 전에는 `spoiler_hits`, 이후 `leak_hits`). 방송 모드에는 `member_id`를 받는다. 새 대조 로직이 필요하면 C7에 올린다. | New |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `eval_results.metric` | `schema.sql`의 `eval_results.value`는 `REAL NOT NULL`인데 지표별 값의 뜻(0/1 방향, 단위, `case_id` 규칙)이 없다. C4의 `unjudged`와 C3의 토큰 "알 수 없음"을 적을 방법도 없어, U6이 미판정을 위반 0건(통과)으로 셀 수 있다. | 지표별 값 정의를 표로 적고, 미판정과 알 수 없음의 표현(별도 지표 행 또는 행 생략과 분모 규칙)을 정한다. | New |
| R-06 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C5 `broadcast_runs.stage_ms` | NFR6은 검색, 생성, 검사, 전송 시간을 요구하지만 `stage_ms`에는 생성, 검사, 전송이 없다. `first_message`의 시작점(NFR2는 답장 선택 시점)도 없다. 일부를 보낸 뒤 차단되거나 시간 초과된 경우의 `status`도 정해지지 않아 U6의 지연·차단 집계가 달라진다. | `stage_ms` 키를 NFR6에 맞추고, 시간의 시작점과 `status` 우선순위를 적는다. | New |
| R-07 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C6 서버 설정 | API 백엔드 세 종류는 모두 `model`이 필수인데 생성 모델과 답장 선택용 작은 모델 설정이 없다. Q1에서 고른 FastAPI + uvicorn도 계약 요약에 없다. FastAPI는 기본으로 모르는 필드를 무시하므로 `additionalProperties: false`에는 별도 설정이 필요하다. | 모델 설정 이름을 추가하고, FastAPI 선택과 `extra="forbid"`를 적는다. | New |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `Backend.stream(on_usage)` | `react`가 `on_usage`를 넘기면 서명이 `(system, prompt)`인 CLI 백엔드 넷, `FakeBackend`, `RecordingBackend`는 `TypeError`가 난다. "부르지 않아도 된다"만으로는 인자를 받아야 하는지 알 수 없다. | 모든 구현이 `on_usage=None`을 받아야 한다고 적는다. | New |
| R-09 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/contract-design/contract-summary.md > C3 `check_message`와 C7 `leak_hits` | 계약은 "예외면 차단"이고 `unit-of-work`는 손코딩이 비어 있으면 지금의 `spoiler_hits`로 돈다고 한다. `leak_hits`가 `NotImplementedError`인 동안 모든 메시지가 차단된다. | 손코딩 전에 U4의 `check_message`가 어떤 경로를 쓰는지 명시한다. | New |

### Summary

단위 사이 함수 서명이 기존 코드의 주입 방식과 맞지 않아 그대로는 구현할 수 없고, 방송의 핵심인 `react` 확장 계약이 비어 있다. C6 HTTP 계약과 C2 스키마 변경에서는 구현을 막는 문제를 찾지 못했다. 코드 시험은 실행하지 않았다(설계 단계 리뷰).
