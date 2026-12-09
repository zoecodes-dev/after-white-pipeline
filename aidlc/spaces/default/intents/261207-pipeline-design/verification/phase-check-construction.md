# Construction 단계 점검

**Collaborator:** aidlc-pipeline-deploy-agent

| 단계 | 상태 | 비고 |
|---|---|---|
| u1~u6 코드 생성 | 완료 | 각 unit 계획·요약·추적 기록 있음 |
| Build and Test | 완료(실패 수용) | 586 통과, 25 건너뜀(사람이 쓰는 함수) |
| CI Pipeline | 승인 대기 | `ci-config.md`, `quality-gates.md` |

## 열린 항목

- 교차 unit 추적 실패: FR2.1, FR2.3, NFR2 미검증. Build and Test에서 "Accept failure"로 수용했다.
- 사람이 쓸 함수: `guard.leak_hits`, `retrieval.py`의 `vector_search`·`keyword_search`·`rrf`·`hybrid_search`.
- 실제 API 호출 측정: NFR2, NFR3, 누설률 표.
- 배포(bolt 8)는 이 계획 밖이다.

## 커밋 상태

u4~u6과 Build and Test 변경은 아직 커밋하지 않았다.
