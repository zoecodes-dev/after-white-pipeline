## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Iteration:** 1
**Date:** 2026-12-07T21:40:51Z
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > CanonCore, Ingest, 데이터 소유, 컴포넌트 요약 | 정본을 실행 중에 어디서 읽는지 정해지지 않았음. CanonCore는 `canon.py` "유지"인데, 현재 코드는 JSON을 메모리에 읽으며 `Fact`에 `fact_id`와 `superseded_by`가 없음. 따라서 지식 한계를 fact_id 제외 목록으로 바꾸는 일(ADR-003)과 "대체되지 않은 것" 규칙을 지금 코드로는 할 수 없음. 정본 테이블 소유는 CanonCore인데 적재는 Ingest가 함. `facts`와 `chunks`에는 자연 키가 없어 두 번 적재해도 같게 만드는(FR1.1) 기준이 없음. `canon.json`의 편에는 `published_at`이 없어 적재 뒤 `publish_state`는 0이고, 이를 바꾸는 주체도 없음. | 실행 경로의 정본 원천(JSON 또는 DB)을 하나 정하고, 정본 테이블에 쓰는 컴포넌트를 하나로 맞출 것. 사실의 고정 식별자(재적재 키)와 `published_seq`를 정하는 주체를 적고, CanonCore를 "확장"으로 바꿀 것. | New |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Guard, Broadcast | 보내기 전 게이트가 두 가지를 놓침. (1) 대조 대상이 CanonCore의 "숨은 사실"(팬 기준)뿐이라, 팬에게는 공개됐지만 그 멤버는 모르는 `knowledge_limits` 사실을 멤버가 말해도 통과함. Retrieval에서 빼도 위드 답장에 그 내용이 있으면 따라 말할 수 있음. (2) 이름, 학교, 사는 곳을 옮기지 않는 명세 규칙(`no_personal_info_in_reactions`)은 기억 저장 전에만 거름. 이번 답장의 개인 정보를 멤버가 되풀이하면 모두에게 방송됨. | Guard 입력에 member_id 기준의 지식 한계를 넣을 것. 개인 정보 반복을 전송 전에 막을지 정하고, 막지 않으면 ADR에 남는 위험과 평가 기준을 적을 것. "비밀 존재 확인" 판정 방식(규칙, 모델 중 무엇인지)도 한 줄 적을 것. 현재 의존(CanonCore, Embedding)만으로는 거절 말투를 어떻게 잡는지 알 수 없음. | New |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > 방송 한 번의 흐름 2-4, 8단계, Memory | 팬 기억이 만들어지고 쓰이는 길이 끊겨 있음. Memory는 "보낸 메시지만 저장"하고 8단계 입력도 보낸 메시지뿐이라, 위드가 한 말(예: 시험 기간)로 팬 기억을 만들 입력이 없음. 또 선택은 답장 최대 3개를 넘기는데, 답장마다 따로 생성하는지 한 번에 생성하는지 없음. 한 번에 생성하면 한 위드의 기억이 다른 위드에게 하는 반응에 섞이고, `reply_id` 하나만 가진 방송 행과도 맞지 않음. | 반응 단위를 "답장 1개당 생성 1회" 등으로 확정하고 NFR2, NFR3 영향을 적을 것. 팬 기억의 입력(fan_id, 답장 본문, 어떤 답장까지 저장하는지)을 8단계와 Memory에 추가하고, 멤버 기억의 "보낸 것만" 규칙과 구분할 것. | New |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Broadcast, WorldState, 데이터 소유 | 남기겠다고 한 기록의 저장 위치가 없음. 방송별 단계 시간, 차단 건수, 토큰(NFR6), 실패 기록(FR4.5), 세계 상태 모순(FR3.3, 모순률 FR5.4)을 담는 엔티티나 테이블이 없음. `broadcasts`는 보낸 메시지 1행이라 전부 차단되거나 시간 초과한 방송은 아무것도 남지 않음. WorldState는 테이블 3개를 소유하지만 DB 의존이 없고 초기 행을 넣는 주체도 없음. 또 FR3.3은 claim으로 상태를 "갱신"하라는데 설계에는 모순 기록만 있고 갱신 규칙이 없음. | 방송 실행 기록과 모순 기록의 엔티티, 소유 컴포넌트를 추가할 것(파일 JSONL이면 그렇게 적을 것). WorldState의 저장·초기화 주체와, 어떤 claim은 상태를 바꾸고 어떤 claim은 모순으로 남기는지 적을 것. | New |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Guard, ProductionAgent, Evaluation | "정본 위반 검사"를 하는 컴포넌트가 실제로는 없음. ProductionAgent는 Guard에 맡기지만 Guard의 책임은 누설 게이트와 말투 지표뿐임. 누설 게이트를 제작 초안에 그대로 쓰면, 제작 층을 쓰는 초안은 숨은 사실 때문에 걸림. FR5.5의 정본 위반 게이트와 FR6.1이 비어 있음. | 정본 위반의 판정 기준과 소유 컴포넌트(Guard의 별도 함수, Evaluation 판정자 등)를 정하고 의존 관계를 맞출 것. | New |
| R-06 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > ProductionAgent, Evaluation (decisions.md에 해당 ADR 없음) | `CLAUDE.md`는 제작 전용 정보가 "어떤 프롬프트에도" 들어가지 않는다고 정함. 그런데 ProductionAgent는 제작 층 포함 정본으로 초안을 생성하고, Evaluation은 숨은 사실을 누설 기준으로 삼아 판정 모델을 부르는 구조라 프롬프트에 들어갈 수 있음. 또 ProductionAgent가 "제작 층을 읽는 유일한 경로"라고 했지만 Guard, Evaluation, Ingest도 CanonCore에서 읽고, 방송 모듈은 같은 CanonCore를 import하므로 import 시험만으로는 분리가 확인되지 않음(FR6.2). | 규칙의 적용 범위(팬 대상 프롬프트만인지, 제작·판정 프롬프트도인지)를 사람이 정해 ADR로 남길 것. 예외가 없으면 제작 에이전트와 누설 판정 방식을 바꿀 것. 분리 시험은 방송 경로가 제작 층 조회를 부르지 않는지 확인하는 기준으로 다시 적을 것. | New |
| R-07 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Retrieval, Chunk | 하이브리드 검색의 키워드 쪽에 쓸 컬럼이나 인덱스가 없고(추가하는 것은 `embed_model`뿐), 한국어 키워드 검색 방식이 미정임. 지식 한계 규칙은 `persona._member_facts`와 새 fact_id 변환 두 곳에 생김. | 키워드 검색 방식을 bolt 2 결정 항목으로 적고, 지식 한계 변환은 한 함수를 "전부 넣기"와 검색이 함께 쓰게 할 것. | New |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/decisions.md > ADR-008 | 멤버 다섯의 작업이 동시에 저장·전송하면 `broadcast_id` 순서와 전송 순서가 다를 수 있음. 클라이언트가 큰 id를 먼저 받고 끊기면 작은 id는 `Last-Event-ID` 재전송에서 빠짐. | 저장과 전송을 한 줄로 직렬화해 id 순서대로 내보내는 규칙을 추가할 것. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 수동 대조 (`components.md` YAML) | `depends_on`/`dependents` 대칭, 순환 없음, 참조 엔티티 선언됨 | 구조 형식에는 문제 없음 |

### Summary

컴포넌트 경계와 의존 방향은 깔끔함. 다만 정본의 실행 원천, 전송 전 게이트의 범위, 팬 기억 흐름, 기록 저장 위치, 정본 위반 검사 담당이 비어 있어 구현자가 추측해야 하므로 승인 전에 사람이 판단할 것을 권함.
