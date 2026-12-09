## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T10:14:42Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/afterwhite/guard.py > PERSONAL_INFO, src/afterwhite/memory.py > Memory._may_keep | 흔한 표현의 이름·사는 곳·학교가 팬 기억에 저장된다. 실행 확인 결과 `나는 민지야`, `저는 김민지예요`, `난 민지야`, `이름은 민지`, `마포구 거주`, `마포구에서 자취 중`, `서울 살아`, `한빛고야`가 모두 빈 목록이다. 저장 대상은 모델이 요약한 문장이라 `마포구 거주` 같은 명사형이 나오기 쉬운데, 패턴은 팬의 1인칭 말투만 잡는다. 답장 대조도 같은 패턴을 써서 함께 놓치고, 계약상 방송 게이트도 이 함수를 쓸 예정이다. | `나는/저는/난 ○○`, `이름은 ○○`, `○○ 거주·자취`, `에` 없는 `○○ 살아` 형태를 패턴과 시험에 더한다. 요약문 형태의 예를 `test_remember_never_stores_personal_info_about_fans`에 넣는다. | New |
| R-02 | Major | src/afterwhite/memory.py > Memory.remember, Memory._store_member | 한 팬의 정보가 다른 팬의 반응 프롬프트로 넘어갈 수 있다. 멤버가 보낸 말은 개인 정보 검사 없이 `member_memories`에 저장되고, 회상은 팬 구분 없이 다음 위드의 질문과 비슷한 순서로 꺼낸다. 멤버가 답장의 이름이나 사정을 되풀이하면 그대로 남는다. `code-summary.md`는 U4에서 막겠다고 적었지만, `remember`는 이미 그 답장을 받고 있다. | 저장 전에 `personal_info_hits`에 걸리는 메시지와 이번 답장에서 뽑힌 구절이 든 메시지를 멤버 기억에서 뺀다. 이를 확인하는 시험을 더한다. 이름 아닌 사정이 되풀이되는 경우를 허용할지는 사람이 정한다. | New |
| R-03 | Minor | src/afterwhite/guard.py > Guard.hidden_hits, tests/test_memory.py > test_extraction_prompt_never_contains_hidden_content | 저장 전·회상 때의 숨은 내용 거르기는 일부만 막는다. 낱말 대조에 걸리는 숨은 사실은 공개 시점 0에서 21개 중 5개, 8에서 9개 중 2개다. 지식 한계도 보지 않는다. 위 시험과 `test_stale_memory_with_now_hidden_words_is_dropped`는 걸리는 문장만 골라 써서, 나머지가 추출 프롬프트와 회상에 들어가도 통과한다. 계약대로 `leak_hits` 전까지의 상태다. | `code-summary.md`와 `EXPERIMENTS.md` #8에 위 비율을 적는다. `leak_hits`를 더할 때 두 시험의 대상을 숨은 사실 전체로 넓힌다. | New |
| R-04 | Minor | src/afterwhite/memory.py > parse_extraction, src/afterwhite/broadcast.py > build_prompt | 팬 답장에서 모델이 뽑은 `context`는 길이 제한이 없고 안쪽 줄바꿈이 남는다. 지시문이나 `[위드 답장]` 같은 칸 제목이 저장되면 이후 그 팬의 반응 프롬프트에 인용 표시 없이 계속 들어가고, 그 반응은 모두가 본다. | 저장 전에 줄바꿈을 공백으로 바꾸고 길이를 자른다. `[기억]` 칸은 지시가 아닌 참고 인용임을 프롬프트에 적는다. | New |
| R-05 | Minor | src/afterwhite/memory.py > Memory._extract | 추출 호출은 `on_usage` 없이 부르고 `Memory`에는 사용량을 받을 길이 없다. 반응마다 한 번씩 드는 비용이 월 2만 원 한도 계산에서 빠진다. | U4 전에 `remember`나 `Memory`에 `on_usage`를 받는 인자를 더할지 정하고, 계약 C3에 반영한다. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| pytest (unit-test-instructions.md의 DB 포함 대상) | 206 passed | `code-summary.md`의 업무 로직 수치와 같다 |
| pytest (`tests` 전체, DB 포함) | 288 passed, 14 skipped | `code-summary.md`의 최종 수치와 같다. 건너뛴 14개는 `handwritten` 대상이다 |
| `personal_info_hits` 임시 문장 확인 | 위 표현에서 빈 목록 | 첫 번째 Major의 근거 |
| `spoiler_hits`의 숨은 사실 적중 수 | 공개 시점 0: 5/21, 8: 2/9 | 첫 번째 Minor의 근거 |

DB 없이 실행한 수치(255 passed, 47 skipped)와 CI는 확인하지 않았다.

### Summary

팬 기억의 `fan_id`·`member_id` 격리, 멤버 기억의 `published_seq` 거르기, C3 서명은 계약과 맞고 시험도 통과한다. 승인 전에 볼 것은 개인 정보 패턴의 빈틈과, 멤버 기억을 통해 한 팬의 정보가 다른 팬에게 넘어갈 수 있는 경로다.
