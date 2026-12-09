## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T02:01:24Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | src/afterwhite/guard.py > Guard.hidden_hits, spoiler_hits, leak_hits | 숨은 내용 대조가 낱말 6개뿐임. 정본의 비공개(`reveal_after_seq` 없음) 사실 9개를 원문 그대로 `check_message`에 넣었더니 3개만 막힘(공개 시점 4). 위드가 그런 문장을 보내면 선택·생성·검사·추출 모델 프롬프트에 들어갈 수 있고, 모델이 되풀이하면 SSE로 모두에게 나감. `leak_hits`는 아직 `NotImplementedError`이고 어디서도 부르지 않음. 메시지별 검사라 ' / '나 줄바꿈으로 갈라진 낱말, 띄어쓰기를 바꾼 낱말도 지나감. `CHECKER_MODEL`은 선택이며 숨은 사실을 모름 | 사람이 `leak_hits`를 쓰고 `hidden_hits`에 연결할 것(보낸 메시지를 이어 붙여 대조하는 것 포함). 그전에는 서버를 다른 사람에게 열지 말고, 코드 요약의 "남은 한계"에 이 상태를 분명히 적을 것 | New |
| R-02 | Major | src/afterwhite/replies.py > choose, _numbers | 선택 모델의 `risky`에 범위 밖 번호나 문자열이 하나라도 있으면 목록 전체를 버리고 `picks`는 그대로 씀. `{"picks":[1],"risky":[1,99]}`와 `{"picks":[1],"risky":["1"]}` 모두 1번에 공개 반응하는 것을 확인함. 위험하다고 표시한 답장이 방송에 올라감 | `risky`가 있는데 못 읽으면 유효한 번호는 살리거나 그 묶음의 모델 답 전체를 불신해 반응하지 않을 것. 시간 초과·호출 실패 때 낱말 규칙만으로 고르는 동작을 유지할지도 사람이 정할 것. 회귀 시험 추가 | New |
| R-03 | Minor | src/afterwhite/broadcast.py > Hub.publish, react의 send 구간; server.py > sse | 발행 잠금 하나를 DB 저장과 재접속 재전송 조회가 함께 잡고, 전달 중에는 `limit.reschedule(None)`로 시간 제한이 꺼짐. DB 저장이나 조회 하나가 멈추면 다섯 멤버의 전송과 새 SSE 연결이 모두 대기함(FR4.2) | 잠금 안의 저장·조회에 시간 상한(예: `statement_timeout`)을 둘 것 | New |
| R-04 | Minor | src/afterwhite/server.py > sse | 첫 연결에서 아직 메시지를 하나도 못 받은 시청자는 `Last-Event-ID`가 없어, 끊겼다 붙으면 그 사이 메시지를 못 받음 | 연결 시 현재 마지막 `broadcast_id`를 `id:`로 내려 주거나, 이 한계를 코드 요약에 적을 것 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `pytest -q` (임시 PostgreSQL) | 526 passed, 25 skipped | 코드 요약의 수치와 일치. 건너뛴 것에 `leak_hits` 시험이 있어 통과가 누설 방지를 뜻하지 않음 |
| 가짜 모델 확인(`choose`, `check_message`) | 위 두 결과 재현 | Critical과 Major의 근거. 실제 모델 호출 없음 |

### Summary

방송 파이프라인의 실패 처리와 백엔드 제한은 설계대로임. 다만 숨은 내용 검사가 아직 낱말 6개 수준이라 `leak_hits`가 연결되기 전에는 누설 방지를 보장할 수 없음.
