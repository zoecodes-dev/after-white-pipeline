## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Iteration:** 1
**Date:** 2026-12-07T14:18:54Z
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR4.1, 열린 질문 | 위기 신호 답장 처리가 요구사항에 없음. 열린 질문은 "명세에 있는지 확인 필요"라고 했지만 이미 명세에 있음. `seed/personas.json`의 `global_rules.risky_replies`는 공개 반응 대상에서 빼고 따로 처리하라고 정했고, `schema.sql`의 `fan_replies.risky`도 같은 뜻임. FR4.1대로 만들면 자해 등을 담은 답장이 골라져 모두에게 방송될 수 있음. | FR4에 "위기 신호 답장은 선택 대상에서 제외하고 `risky`로 기록"을 Must로 추가하고, 판정 방식과 시험용 입력을 통과 기준으로 적을 것. "따로 처리"의 범위(기록만 / 별도 안내)는 사람이 정하고, 열린 질문 문장은 바로잡을 것. | New |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > NFR1, FR4.3, FR4.4, FR5.5 | 보내는 메시지의 누설 기준이 없음. NFR1의 "누설 0"은 카드와 검색 결과만 봄. FR4.3의 "검사"는 무엇을 막는지(누설, 비밀 암시, 개인 정보, 말투) 적지 않음. 현재 검사는 핵심어 방식이라 암시형 거절을 놓침(`EXPERIMENTS.md` #6). "비밀이 있다는 사실도 확인하지 않는다"와 명세의 개인 정보 비반복 규칙에는 통과·실패 기준이 없음(후자는 가정에만 있음). | FR4.3에 전송을 막는 검사 항목과 기록만 하는 항목을 나열할 것. 생성 출력에 대한 목표(평가 세트에서 누설·비밀 암시·개인 정보 반복 몇 건 이하, 누가 판정하는지)를 NFR1이나 FR5.5에 추가할 것. | New |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR4.1 | 가장 먼저 지키겠다고 한 답장 선택(Q2)을 시험할 수 없음. 묶는 기준(시간 창 또는 개수), 고르는 개수("몇 개"), 선택 기준, 안 고른 답장의 처리, 답장이 없거나 몰릴 때의 동작이 없음. 방송의 `message`(멤버가 먼저 보냄)와 `interjection`(끼어들기)이 이번 범위인지도 적혀 있지 않음. | 묶음 창, 선택 상한, 선택 기준, 빈 큐와 큐 상한 동작을 수치나 규칙으로 적을 것. 먼저 보내기와 끼어들기는 범위 안 또는 범위 밖에 명시할 것. | New |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR3.1-FR3.3 | 기억 쓰기에 통과 기준이 없고 자를 범위가 불명확함. "방송에 필요한 부분은 Must, 나머지 Should"가 어느 항목인지 알 수 없음. 저장 기준·요약·최근성 점수의 정의가 없음. 저장한 멤버 발화와 사건이 나중에 검색될 때 공개 시점·`knowledge_limits` 필터를 받는지, 차단된 메시지를 저장하지 않는지도 빠져 있음. | FR3.1-3.3 각각에 Must/Should를 붙이고 확인 가능한 기준을 적을 것. 기억에도 공개 범위 필터가 적용되고 차단 메시지는 저장하지 않는다고 명시한 뒤 NFR1 시험 대상에 넣을 것. | New |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR2 (`docs/units.md` bolt 2 대비) | bolt 2 완료 기준의 `iterative_scan`과 인덱스 유무 비교가 어느 요구사항에도 없음. `EXPERIMENTS.md` #2에서 "측정으로 정한다"고 채택한 항목이고, 빠지면 공개 범위 필터 뒤 검색 결과가 k개보다 모자라는 문제가 검증되지 않음. | FR2에 "필터 후에도 공개분이 충분하면 k개를 반환한다"와 인덱스 유무 비교(재현율·지연 기록)를 추가하거나, 뺄 거라면 범위 밖에 이유와 함께 적을 것. | New |
| R-06 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR3.2, FR4.1, FR4.7, 범위 밖 | 위드를 식별하는 방법이 없음. 계정과 인증은 범위 밖인데, 팬별 기억 분리(FR3.2)와 `fan_replies.fan_id`는 식별자가 있어야 함. 답장을 어떤 입구로 받는지도 요구사항에 없음. | 데모에서 쓸 식별 방식(예: 서버가 발급한 임의 ID)과 답장 접수 인터페이스를 요구사항이나 가정으로 적고, 남의 ID를 넣는 경우를 어디까지 막을지 정할 것. | New |
| R-07 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR5.1, FR5.2, FR5.4 | 포트폴리오 측정값의 정의가 없음. 후보 모델 목록, 거절 정확도의 정답 라벨, 드리프트 점수, 멤버 간 모순률을 잴 시나리오가 정해지지 않음. 지금 시나리오 10개는 모두 멤버 한 명의 단발 반응이라 50턴 드리프트와 모순률을 잴 수 없음. | 지표마다 분자·분모, 입력 세트, 판정자를 한 줄씩 적고, 50턴·모순률용 시나리오를 새로 만드는 일을 요구사항에 넣을 것. | New |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR4.4, FR4.5 | 재생성 1회도 걸렸을 때, 앞서 보낸 메시지가 있을 때의 동작과 백엔드 시간 제한 값이 없음. 재생성 단위가 메시지인지 반응 전체인지도 불명확함. | 두 번째 실패 시 동작(해당 반응 종료 후 기록 등), 재생성 단위, 시간 제한 초를 적을 것. | New |
| R-09 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/requirements-analysis/requirements.md > FR6.1 | "2단계 콘티 초안"의 입력, 출력 형식, 정본 위반 판정 기준이 없음. "2단계"가 이야기 단계인지 생성 절차인지 읽는 사람이 알 수 없음. | 용어를 풀어 쓰고 입력·출력·위반 판정 기준을 한두 줄 추가할 것. | New |

### Summary

bolt 2~7의 뼈대와 제약은 잘 옮겼고 `traceability.json`의 ID는 `requirements.md`와 일치함. 다만 명세에 이미 있는 위기 답장 제외 규칙이 빠졌고, 방송 선택·전송 전 검사·측정 지표가 통과·실패를 가를 만큼 정해지지 않아 승인 전에 보완이 필요함.
