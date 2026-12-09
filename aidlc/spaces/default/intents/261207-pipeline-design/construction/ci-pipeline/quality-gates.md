# 품질 게이트

**Collaborator:** aidlc-pipeline-deploy-agent

병합 전에 통과해야 하는 검사와, 통과해도 사람이 확인해야 하는 것을 나눈다. 근거는 `build-and-test-summary.md`, `cross-unit-traceability.md`다.

## 자동 게이트 (CI가 강제)

| 게이트 | 기준 | 현재 |
|---|---|---|
| 구문·import | `compileall src scripts` 오류 0 | 통과 |
| 테스트 | `pytest -q -rs` 실패 0 (DB 서비스 포함) | 통과: 586 통과, 25 건너뜀 |
| 건너뜀 가시성 | 건너뛴 건수와 사유가 로그에 남음 | `-rs`로 충족 |

## 사람이 확인하는 게이트 (CI 밖)

| 항목 | 이유 | 담당 |
|---|---|---|
| `guard.leak_hits` 구현과 테스트 11건 | 핵심 함수는 사람이 먼저 쓴다 | 사람 |
| `retrieval.py` 검색 4종과 테스트 14건 | 같음 | 사람 |
| NFR2 실제 모델 응답 시간, NFR3 비용 예산 | 실제 API 호출이 필요해 CI에 키를 두지 않는다 | 사람(로컬) |
| 누설률 표 | 실제 모델 호출 필요 | 사람(로컬) |

## 약해지면 안 되는 테스트

`test_no_production_terms_in_prompt`, `test_prompt_never_contains_hidden_facts`는 삭제·skip·약화 금지다(루트 CLAUDE.md). 이 둘이 건너뛰어지면 병합하지 않는다.

## 알려진 미충족

`cross-unit-traceability.md`는 FR2.1, FR2.3, NFR2가 미검증이라 실패로 남았고, 위 사람 게이트가 끝나기 전까지 수용한 상태다(Build and Test에서 "Accept failure"). 사람이 두 함수를 구현하면 25건이 건너뜀에서 통과로 바뀌어야 하며, 그때 이 게이트의 "건너뜀 0"으로 올린다.

## Sources

- [desc] `build-and-test-summary.md`, `cross-unit-traceability.md`
- [memory:M1] 루트 CLAUDE.md: 제작 전용 정보 테스트 약화 금지

## Assumptions & Open Questions

- 건너뜀 0 요구는 사람이 쓰는 두 함수를 구현한 뒤 켠다. 그 전에 켜면 CI가 항상 실패한다.
