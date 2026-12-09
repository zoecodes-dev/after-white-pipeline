## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T00:02:04Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work-dependency.md > yaml `u4-broadcast.depends_on`, 동시에 할 수 있는 것 | 토큰 사용량 기록(Backends, `llm.py`)은 U3 책임인데, U4의 `broadcast_runs`(NFR3, NFR6)도 토큰을 기록해야 한다. U4는 U3에 의존하지 않고 병렬로 만들 수 있다고 되어 있다. 지금 `llm.py`에는 사용량을 알려 주는 코드가 없어, U4는 자기 의존 단위만으로는 토큰 기록을 만들거나 시험할 수 없다. | Backends 사용량 보고를 U1이나 U2처럼 U3과 U4가 함께 의존하는 단위로 옮기거나, U4가 U3에 의존하게 한다. | New |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work.md > U1 경계, U3 책임; unit-of-work-dependency.md > 마지막 문장 | U3은 지금의 `broadcast.react`를 그대로 써서 검색 방식을 비교한다고 한다. 그런데 `react`는 사실 목록이나 검색 설정을 받지 않고 `system_card(canon, spec, member_id, published_seq)`를 직접 부른다. 그대로 쓰면 하이브리드와 전부 넣기가 같은 카드를 만들어 FR5.3을 할 수 없다. U1이 카드의 사실 공급원을 바꾸면 `react`도 고쳐야 하는데, `broadcast.py`(Broadcast)는 U1 경계에 없고 U4가 확장한다. | 검색한 사실을 `react`에서 카드까지 넘기는 변경을 U1의 책임과 경계에 넣는다. U3의 설명은 "그 인자를 가진 `react`를 쓴다"로 고친다. | New |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work.md > U3 책임, U6 책임 (멤버 간 모순률) | U6이 표로 내는 멤버 간 모순률(FR5.4)을 만들어 내는 단위가 없다. U3은 `broadcast.react`로 시나리오를 돌리는데, 이 경로는 claim 추출이나 세계 상태 반영을 부르지 않는다. `components.md`의 Evaluation 의존 목록에도 Memory와 WorldState가 없다. 연결 지점 표의 "세계 상태 모순 기록"을 채울 호출이 U3 책임에 적혀 있지 않다. | U3 책임에 "응답마다 U2의 claim 추출과 모순 기록을 불러 모순률을 저장"을 넣는다. 또는 모순률을 어느 실행에서 재는지 정하고 의존 관계를 맞춘다. | New |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work-story-map.md > 여러 단위에 걸치는 것, NFR1 행; unit-of-work.md > U2, U3, U4, U5 메모 | ADR-010은 모든 모델 호출(생성, 선택, 요약, 판정, 콘티)의 프롬프트에 숨은 내용이 없는지 기록용 가짜 백엔드로 시험하라고 한다. 단위 메모에서 이 시험을 명시한 곳은 U5뿐이고, U5는 일정이 밀리면 빠지는 Should다. NFR1 행에는 판정 모델과 정본 위반 판정을 부르는 U3이 없다. | U2(요약, claim), U3(판정, 정본 위반), U4(선택, 생성) 완료 기준에 각자의 프롬프트 기록 시험을 적고, NFR1 행에 U3을 넣는다. 공용 기록 백엔드를 먼저 만드는 단위도 정한다. | New |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work.md > 공통 규칙, U1 책임 | NFR4는 CI에서 같은 시험이 돌아야 한다고 하고, ADR-009는 CI에 pgvector 서비스가 필요하다고 한다. 저장소에는 CI 설정이 없고, CI나 시험용 DB 준비를 맡은 단위도 없다. DB가 없는 곳에서 DB 시험이 실패하는지 건너뛰는지도 정해져 있지 않다. 건너뛰면 누설 관련 SQL 시험이 조용히 빠질 수 있고, 건너뛰기는 손코딩 대기 표시와도 섞인다. | U1 책임에 CI와 시험용 pgvector(스키마 적용, 접속 설정, DB 시험 공용 준비 코드)를 넣고, DB가 없을 때의 동작과 CI에서는 건너뛰지 않는다는 규칙을 공통 규칙에 적는다. | New |
| R-06 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work.md > U3, U6 | U3의 누설 판정은 U4가 게이트를 넓히기 전의 `spoiler_hits`(키워드 대조)를 쓰게 된다. U4 완료 전에 낸 결과를 U6이 그대로 쓰면 누설률이 실제 게이트와 다른 기준이 된다. | U6 메모에 "누설률은 U4 게이트가 완성된 뒤 다시 실행한 값"이라고 적고, 결과에 어느 검사를 썼는지 남긴다. | New |
| R-07 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/units-generation/unit-of-work.md > 공통 규칙 셋째 줄 | 건너뛴 시험이 남은 단위는 완료가 아니라면서, 다음 단위는 진행할 수 있어야 한다고 한다. 의존 그래프는 u1 → u2 → (u3, u4)라서, 손코딩이 늦으면 U1이 미완료인 채 뒤 단위를 시작해도 되는지가 승인 시점에 불분명하다. | "코드 생성 승인(뒤 단위 시작 가능)"과 "단위 완료(건너뛰기 0건)"를 구분해 적는다. | New |

### Summary

단위 6개의 큰 의존 방향에는 순환이 없고 FR 28개는 모두 배정되어 있다. 다만 U4(토큰 사용량)와 U3(검색 비교, 모순률)은 적힌 의존과 경계만으로는 완료할 수 없고, 프롬프트 기록 시험과 CI는 맡은 단위가 빠져 있다. 모두 단위 설명과 의존 yaml을 몇 줄 고치면 해결된다.
