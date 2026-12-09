## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 브리프에 지정 없음
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/afterwhite/guard.py > Guard.hidden_hits, spoiler_hits, leak_hits | 숨은 내용 대조가 낱말 6개뿐임. 정본의 비공개(`reveal_after_seq` 없음) 사실 9개를 원문 그대로 `check_message`에 넣었더니 3개만 막힘(공개 시점 4). 위드가 그런 문장을 보내면 선택·생성·검사·추출 모델 프롬프트에 들어갈 수 있고, 모델이 되풀이하면 SSE로 모두에게 나감. `leak_hits`는 아직 `NotImplementedError`이고 어디서도 부르지 않음. 메시지별 검사라 ' / '나 줄바꿈으로 갈라진 낱말, 띄어쓰기를 바꾼 낱말도 지나감. `CHECKER_MODEL`은 선택이며 숨은 사실을 모름 | 사람이 `leak_hits`를 쓰고 `hidden_hits`에 연결할 것(보낸 메시지를 이어 붙여 대조하는 것 포함). 그전에는 서버를 다른 사람에게 열지 말고, 코드 요약의 "남은 한계"에 이 상태를 분명히 적을 것 | Unresolved |
| R-02 | Major | src/afterwhite/replies.py > choose, _numbers | 선택 모델의 `risky`에 범위 밖 번호나 문자열이 하나라도 있으면 목록 전체를 버리고 `picks`는 그대로 씀. `{"picks":[1],"risky":[1,99]}`와 `{"picks":[1],"risky":["1"]}` 모두 1번에 공개 반응하는 것을 확인함. 위험하다고 표시한 답장이 방송에 올라감 | `risky`가 있는데 못 읽으면 유효한 번호는 살리거나 그 묶음의 모델 답 전체를 불신해 반응하지 않을 것. 시간 초과·호출 실패 때 낱말 규칙만으로 고르는 동작을 유지할지도 사람이 정할 것. 회귀 시험 추가 | Resolved (reviewer) |
| R-03 | Minor | src/afterwhite/broadcast.py > Hub.publish, react의 send 구간; server.py > sse | 발행 잠금 하나를 DB 저장과 재접속 재전송 조회가 함께 잡고, 전달 중에는 `limit.reschedule(None)`로 시간 제한이 꺼짐. DB 저장이나 조회 하나가 멈추면 다섯 멤버의 전송과 새 SSE 연결이 모두 대기함(FR4.2) | 잠금 안의 저장·조회에 시간 상한(예: `statement_timeout`)을 둘 것 | Resolved (reviewer) |
| R-04 | Minor | src/afterwhite/server.py > sse | 첫 연결에서 아직 메시지를 하나도 못 받은 시청자는 `Last-Event-ID`가 없어, 끊겼다 붙으면 그 사이 메시지를 못 받음 | 연결 시 현재 마지막 `broadcast_id`를 `id:`로 내려 주거나, 이 한계를 코드 요약에 적을 것 | Resolved (reviewer) |
| R-05 | Minor | src/afterwhite/guard.py > Guard.hidden_hits, leak_hits_written | 시작 검사는 빈 글, 멤버 없음, 임베더 없음으로 한 번만 부름. `leak_hits`를 나눠 쓰다가 멤버나 임베더 갈래에 `NotImplementedError`가 남으면 서버는 시작하고, 실행 중에는 그 예외를 조용히 삼켜 `leak_hits` 결과 전체 없이 낱말 대조만 함 | `ALLOW_KEYWORD_GATE=1`이 아닐 때는 실행 중의 `NotImplementedError`를 삼키지 말고 차단되게 할 것. 또는 `leak_hits`를 한 번에 끝까지 써야 한다고 코드 요약에 적을 것 | New |

> R-01 Reviewer note: 연결은 됨: `hidden_hits`가 `leak_hits` 결과를 합치고, `leak_hits`가 비어 있으면 서버가 시작을 거절하며, 남은 한계도 코드 요약에 적힘. 그래서 기본 설정에서는 다른 사람에게 열리지 않아 심각도를 낮춤. `leak_hits` 본문은 사람 몫으로 비어 있어 `ALLOW_KEYWORD_GATE=1`에서는 여전히 낱말 대조뿐임. 나뉜 메시지를 이어 붙인 대조는 아직 없음: 게이트가 메시지 하나씩만 넘기므로 `leak_hits`를 써도 두 메시지에 갈라진 내용은 지나감. 서버를 열기 전에 `leak_hits` 작성과 함께, `broadcast.py`의 게이트가 앞서 보낸 메시지를 이어 붙여 대조하게 할 것

> R-02 Reviewer note: `risky` 값에서 숫자로 읽히는 것을 모두 후보에서 뺌. 범위 밖 값과 문자열이 섞인 사례의 회귀 시험이 통과함. 시간 초과·호출 실패 때 낱말 규칙으로 고르는 동작은 계획대로 유지됨

> R-03 Reviewer note: 발행 저장과 SSE 시작 조회에 3초 상한이 있고, 표를 잠근 실제 DB 시험에서 잠금이 풀림. DB가 취소에도 답하지 않으면 psycopg의 취소 대기 때문에 3초보다 길어질 수 있으나 끝없이 잡지는 않음

> R-04 Reviewer note: 첫 연결에 `id:`만 담은 블록을 내려 재접속 때 `Last-Event-ID`가 생김. 관련 시험 통과

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `pytest -q` (127.0.0.1:5433 PostgreSQL) | 542 passed, 25 skipped | 코드 요약의 수치와 일치. 건너뛴 시험에 `leak_hits`가 있어 통과가 누설 방지를 뜻하지 않음. 실제 모델 호출 없음 |

### Summary

앞선 지적 중 R-02~R-04는 고쳐졌고 Step 20~24에서 막을 만한 새 문제는 찾지 못함. READY는 누설 방지가 끝났다는 뜻이 아님: `leak_hits`와 이어 붙인 대조가 들어가기 전에는 `ALLOW_KEYWORD_GATE=1`로 띄운 서버를 다른 사람에게 열면 안 됨.
