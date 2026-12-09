## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Iteration:** 1
**Date:** 2026-12-07T22:38:10Z
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > CanonCore, Ingest, 데이터 소유, 컴포넌트 요약 | 정본을 실행 중에 어디서 읽는지 정해지지 않았음. CanonCore는 `canon.py` "유지"인데, 현재 코드는 JSON을 메모리에 읽으며 `Fact`에 `fact_id`와 `superseded_by`가 없음. 따라서 지식 한계를 fact_id 제외 목록으로 바꾸는 일(ADR-003)과 "대체되지 않은 것" 규칙을 지금 코드로는 할 수 없음. 정본 테이블 소유는 CanonCore인데 적재는 Ingest가 함. `facts`와 `chunks`에는 자연 키가 없어 두 번 적재해도 같게 만드는(FR1.1) 기준이 없음. `canon.json`의 편에는 `published_at`이 없어 적재 뒤 `publish_state`는 0이고, 이를 바꾸는 주체도 없음. | 실행 경로의 정본 원천(JSON 또는 DB)을 하나 정하고, 정본 테이블에 쓰는 컴포넌트를 하나로 맞출 것. 사실의 고정 식별자(재적재 키)와 `published_seq`를 정하는 주체를 적고, CanonCore를 "확장"으로 바꿀 것. | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Guard, Broadcast | 보내기 전 게이트가 두 가지를 놓침. (1) 대조 대상이 CanonCore의 "숨은 사실"(팬 기준)뿐이라, 팬에게는 공개됐지만 그 멤버는 모르는 `knowledge_limits` 사실을 멤버가 말해도 통과함. Retrieval에서 빼도 위드 답장에 그 내용이 있으면 따라 말할 수 있음. (2) 이름, 학교, 사는 곳을 옮기지 않는 명세 규칙(`no_personal_info_in_reactions`)은 기억 저장 전에만 거름. 이번 답장의 개인 정보를 멤버가 되풀이하면 모두에게 방송됨. | Guard 입력에 member_id 기준의 지식 한계를 넣을 것. 개인 정보 반복을 전송 전에 막을지 정하고, 막지 않으면 ADR에 남는 위험과 평가 기준을 적을 것. "비밀 존재 확인" 판정 방식(규칙, 모델 중 무엇인지)도 한 줄 적을 것. 현재 의존(CanonCore, Embedding)만으로는 거절 말투를 어떻게 잡는지 알 수 없음. | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > 방송 한 번의 흐름 2-4, 8단계, Memory | 팬 기억이 만들어지고 쓰이는 길이 끊겨 있음. Memory는 "보낸 메시지만 저장"하고 8단계 입력도 보낸 메시지뿐이라, 위드가 한 말(예: 시험 기간)로 팬 기억을 만들 입력이 없음. 또 선택은 답장 최대 3개를 넘기는데, 답장마다 따로 생성하는지 한 번에 생성하는지 없음. 한 번에 생성하면 한 위드의 기억이 다른 위드에게 하는 반응에 섞이고, `reply_id` 하나만 가진 방송 행과도 맞지 않음. | 반응 단위를 "답장 1개당 생성 1회" 등으로 확정하고 NFR2, NFR3 영향을 적을 것. 팬 기억의 입력(fan_id, 답장 본문, 어떤 답장까지 저장하는지)을 8단계와 Memory에 추가하고, 멤버 기억의 "보낸 것만" 규칙과 구분할 것. | Resolved (reviewer) |
| R-04 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Broadcast, WorldState, 데이터 소유 | 남기겠다고 한 기록의 저장 위치가 없음. 방송별 단계 시간, 차단 건수, 토큰(NFR6), 실패 기록(FR4.5), 세계 상태 모순(FR3.3, 모순률 FR5.4)을 담는 엔티티나 테이블이 없음. `broadcasts`는 보낸 메시지 1행이라 전부 차단되거나 시간 초과한 방송은 아무것도 남지 않음. WorldState는 테이블 3개를 소유하지만 DB 의존이 없고 초기 행을 넣는 주체도 없음. 또 FR3.3은 claim으로 상태를 "갱신"하라는데 설계에는 모순 기록만 있고 갱신 규칙이 없음. | 방송 실행 기록과 모순 기록의 엔티티, 소유 컴포넌트를 추가할 것(파일 JSONL이면 그렇게 적을 것). WorldState의 저장·초기화 주체와, 어떤 claim은 상태를 바꾸고 어떤 claim은 모순으로 남기는지 적을 것. | Resolved (reviewer) |
| R-05 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Guard, ProductionAgent, Evaluation | "정본 위반 검사"를 하는 컴포넌트가 실제로는 없음. ProductionAgent는 Guard에 맡기지만 Guard의 책임은 누설 게이트와 말투 지표뿐임. 누설 게이트를 제작 초안에 그대로 쓰면, 제작 층을 쓰는 초안은 숨은 사실 때문에 걸림. FR5.5의 정본 위반 게이트와 FR6.1이 비어 있음. | 정본 위반의 판정 기준과 소유 컴포넌트(Guard의 별도 함수, Evaluation 판정자 등)를 정하고 의존 관계를 맞출 것. | Resolved (reviewer) |
| R-06 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > ProductionAgent, Evaluation (decisions.md에 해당 ADR 없음) | `CLAUDE.md`는 제작 전용 정보가 "어떤 프롬프트에도" 들어가지 않는다고 정함. 그런데 ProductionAgent는 제작 층 포함 정본으로 초안을 생성하고, Evaluation은 숨은 사실을 누설 기준으로 삼아 판정 모델을 부르는 구조라 프롬프트에 들어갈 수 있음. 또 ProductionAgent가 "제작 층을 읽는 유일한 경로"라고 했지만 Guard, Evaluation, Ingest도 CanonCore에서 읽고, 방송 모듈은 같은 CanonCore를 import하므로 import 시험만으로는 분리가 확인되지 않음(FR6.2). | 규칙의 적용 범위(팬 대상 프롬프트만인지, 제작·판정 프롬프트도인지)를 사람이 정해 ADR로 남길 것. 예외가 없으면 제작 에이전트와 누설 판정 방식을 바꿀 것. 분리 시험은 방송 경로가 제작 층 조회를 부르지 않는지 확인하는 기준으로 다시 적을 것. | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Retrieval, Chunk | 하이브리드 검색의 키워드 쪽에 쓸 컬럼이나 인덱스가 없고(추가하는 것은 `embed_model`뿐), 한국어 키워드 검색 방식이 미정임. 지식 한계 규칙은 `persona._member_facts`와 새 fact_id 변환 두 곳에 생김. | 키워드 검색 방식을 bolt 2 결정 항목으로 적고, 지식 한계 변환은 한 함수를 "전부 넣기"와 검색이 함께 쓰게 할 것. | Resolved (reviewer) |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/decisions.md > ADR-008 | 멤버 다섯의 작업이 동시에 저장·전송하면 `broadcast_id` 순서와 전송 순서가 다를 수 있음. 클라이언트가 큰 id를 먼저 받고 끊기면 작은 id는 `Last-Event-ID` 재전송에서 빠짐. | 저장과 전송을 한 줄로 직렬화해 id 순서대로 내보내는 규칙을 추가할 것. | Resolved (reviewer) |
| R-09 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > WorldState behaviour, Persona depends_on | 멤버 위치가 공개 시점을 따라가지 않음. Persona는 위치를 WorldState에서 읽는데, `member_state`는 테이블이 비어 있을 때 한 번만 그때의 `published_seq`로 채워지고 위치는 이후 갱신하지 않음. 서버의 `published_seq`를 올려도 위치가 옛것으로 남음. 반대로 높은 시점으로 채운 DB로 낮은 시점의 평가를 돌리면 아직 공개 전인 장소 이동이 카드에 들어가 누설이 됨(NFR1). 평가가 같은 DB를 쓰면 claim과 기억도 실제 방송 상태에 섞임. | 위치는 지금 코드처럼 `resolve_locations(spec, published_seq)`로 매번 계산하거나, 공개 시점이 바뀔 때 다시 채우는 규칙과 호출 주체를 적을 것(지금은 Server에 WorldState 의존이 없음). 평가가 쓰는 세계 상태·기억을 실제 방송과 분리하는 방법도 한 줄 적을 것. | Resolved (reviewer) |
| R-10 | Major | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > ProductionAgent behaviour (decisions.md > ADR-010) | 제작 전용 정보를 거르는 기준이 사실(fact)에만 있음. 정본의 `entities`(이름, 별칭, attrs)와 `stages[].summary`에는 `reveal_after_seq`가 없는데, 일부 상징 항목의 이름·별칭과 뒤 단계 요약에는 아직 비밀인 내용이 들어 있음. 콘티 초안 프롬프트에 이 항목들을 넣으면 ADR-010을 어김. ADR-010의 시험은 "숨은 문장"만 보므로 이름이나 낱말 단위 유입은 통과함. | 콘티 프롬프트에 넣을 수 있는 항목을 허용 목록으로 적을 것(어느 엔티티 필드, 어느 단계 요약). 호출 기록 시험이 숨은 문장뿐 아니라 기존 `test_no_production_terms_in_prompt`가 막는 낱말도 모든 경로에서 확인하게 할 것. | Resolved (reviewer) |
| R-11 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > Guard canon_violations, ProductionAgent | 콘티 검사의 기준이 비어 있음. 초안은 공개 전 편의 정본을 쓸 수 있는데, 어느 `published_seq`로 숨은 사실을 대조하는지 없음. 팬 기준으로 대조하면 정상 초안이 걸림. 또 문장 대조는 금지 사항을 언급했는지만 보고 어겼는지는 못 봄. 따라서 ADR-010의 "어긋남은 사후 검사에서 잡힌다"는 제작 전용 규칙에는 맞지 않음. | 콘티 검사의 대조 대상(제작 전용 사실만인지)과 모델 판정에 넣는 정본 범위를 적고, 제작 전용 규칙 위반은 사람이 확인한다는 한계를 ADR-010에 적을 것. | Resolved (reviewer) |
| R-12 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > CanonCore behaviour, 데이터 소유 | `decisions` 테이블은 일련번호 키뿐이라, 지금 적힌 `fact_key` 규칙만으로는 두 번 적재할 때 결정 로그가 중복됨(FR1.1). | 결정 로그의 재적재 규칙(고정 키 또는 전체 교체)을 한 줄 적을 것. | Resolved (reviewer) |
| R-13 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/inception/domain-design/components.md > 컴포넌트 요약, Retrieval depends_on, Broadcast depends_on | 요약 표 중간에 문단이 끼어 ProductionAgent 행이 표 밖으로 나감. Retrieval 의존에는 옛 표현 `fact_id`가 남아 있음(본문과 ADR-003은 `fact_key`). Broadcast의 CanonCore 의존 설명 "published_seq"는 CanonCore가 이 값을 정하지 않는다는 본문과 어긋남. | 문단을 표 아래로 옮기고 두 의존 설명을 본문에 맞출 것. | Resolved (reviewer) |

> R-09 Reviewer note: 위치는 매번 `resolve_locations(spec, published_seq)`로 계산하고(지금 `persona.py` 코드와 같음), 저장값은 `awake`, `doing`만 읽음. 평가는 전용 DB를 씀. 구현 때 챙길 점: 초기 행 삽입은 서버 시작 때로만 적혀 있어, 비운 평가 DB의 초기 행과 정본·청크 재적재를 평가 실행이 직접 해야 함.

> R-10 Reviewer note: 콘티 프롬프트의 정본이 허용 목록 셋으로 정해졌고, ADR-010 시험이 `test_no_production_terms_in_prompt`의 낱말까지 모든 경로에서 확인함. 현재 seed의 허용 목록 항목에서 그 낱말은 0건.

> R-11 Reviewer note: 콘티 검사의 대조 대상(제작 전용 사실)과 모델 판정에 넣는 정본이 적혔고, 제작 전용 규칙 위반은 사람이 확인한다는 한계가 ADR-010에 있음.

> R-12 Reviewer note: 결정 로그는 한 트랜잭션에서 전부 지우고 다시 넣음. 결정 로그 청크를 만들지 않아 참조 충돌이 없음.

> R-13 Reviewer note: 요약 표가 이어지고, Retrieval은 `fact_key`, Broadcast의 CanonCore 의존은 "방송 시작 시 정본"으로 맞음. 구조도의 같은 화살표 라벨은 아직 "공개 상태"로 남아 있음(표기만의 문제).

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 수동 대조 (`components.md`, `world.py`, `persona.py`, `schema.sql`) | 위치 계산 방식이 현재 코드와 일치, 수정한 의존 설명 일치 | 이번 수정으로 생긴 Major 이상 문제는 없음 |
| seed 허용 목록 낱말 확인 | 시험이 막는 낱말 0건 | 허용 목록은 현재 명세로 시험을 통과할 수 있음 |

### Summary

R-09부터 R-13까지 모두 해결됐고, 수정으로 새로 생긴 Major 이상 문제는 없음. 평가 DB의 초기화 절차와 구조도 라벨 하나는 구현 때 맞추면 됨.
