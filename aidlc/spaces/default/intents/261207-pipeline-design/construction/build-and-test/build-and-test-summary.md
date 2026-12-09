# Build and Test 요약

## 전체 상태

빌드와 모든 시험 명령은 통과했다(586 passed, 25 skipped). 다만 사람이 쓰는 함수와 실제 API 측정이 필요한 목표 네 가지가 확인되지 않았다. 그래서 이 단계는 **성공이 아니라 확인되지 않은 항목이 있는 상태**다.

## 시험 종류

| 종류 | 파일 |
|---|---|
| 단위 시험 | 각 단위의 `unit-test-instructions.md` |
| 통합 시험 | `integration-test-instructions.md` (Standard 전략) |
| 성능·보안 | 만들지 않음(Standard 전략). 지연 측정은 `scripts/measure_broadcast.py`, 평가는 `scripts/run_eval.py` |

## 커버리지 기대

하한 없음. 단위마다 5~8개 시험과 회귀 시험을 두었고, 기존 시험이 모두 통과해야 한다.

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| NFR1-card | requirements.md NFR1 | 모든 멤버 × 공개 시점 0~8의 카드와 모든 모델 호출 경로의 프롬프트에 숨은 사실·제작 용어 0건 | 0건. 두 보호 시험과 호출 기록 시험 통과 | `tests/test_persona.py`, `test_guard.py`, `test_production.py`, `test_broadcast.py`, `test_replies.py`, `test_evaluation.py` (전체 586 passed) | build-and-test | Met |
| NFR1-search | requirements.md NFR1 | 검색 결과에 숨은 사실 0건 | 검색 함수 시험 14건이 건너뛰어짐 | `test-results.md` | 사람(`retrieval.py`) | Unverified |
| NFR1-gate | requirements.md NFR1 | 전송 메시지에 숨은 사실 0건 | 낱말 대조만 시험됨. 의미 대조 시험 11건 건너뜀 | `test-results.md`, `tests/test_guard.py` | 사람(`guard.leak_hits`) | Unverified |
| NFR2 | requirements.md NFR2 | 첫 메시지 p50 ≤ 3s, p95 ≤ 6s (API, 10명) | 측정 안 함 | `test-results.md` | 사람(API 키로 측정) | Unverified |
| NFR3-record | requirements.md NFR3 | 평가 실행마다 토큰과 추정 비용 기록 | 기록·표 시험 통과 | `tests/test_evaluation.py`, `tests/test_report.py` | build-and-test | Met |
| NFR3-budget | requirements.md NFR3 | 월 2만 원 이내 | 실제 사용량 없음 | `test-results.md` | 사람 | Unverified |
| NFR4-tests | requirements.md NFR4 | `pytest -q` 통과, 실제 API 없이 통과 | 586 passed, 25 skipped, 0 failed | `test-results.md` | build-and-test | Met |
| NFR4-CI | requirements.md NFR4 | CI에서 같은 시험이 돈다 | 해당 없음: CI Pipeline이 뒤에 있음. CI Pipeline이 이 시험을 CI에서 돌리게 만든다 | `aidlc-state.md` | ci-pipeline | N/A |
| NFR5 | requirements.md NFR5 | 배포 경로에 API 키 백엔드만, 키는 환경 변수로만 | CLI 백엔드·키 없음이면 서버 시작 실패 시험 통과 | `tests/test_server.py` | build-and-test | Met |
| NFR6 | requirements.md NFR6 | 방송마다 단계별 시간·차단 수·토큰 기록 | `broadcast_runs` 기록 시험 통과 | `tests/test_broadcast.py`, `tests/test_server.py` | build-and-test | Met |
| NFR7 | requirements.md NFR7 | 결과에 모델·임베딩·검색 방식·커밋 저장 | 설정 저장·표 표시 시험 통과 | `tests/test_evaluation.py`, `tests/test_report.py` | build-and-test | Met |
| FR2.1, FR2.3 | requirements.md FR2 | 하이브리드 검색(벡터·키워드·RRF) | 함수 본문이 없고 단위 추적에서 미충족 | `cross-unit-traceability.md` | 사람(`retrieval.py`) | Unverified |

## 준비 상태

- 빌드 준비: 됨
- 시험 준비: 됨
- 배포 준비: 아님. 사람이 쓰는 두 함수(`leak_hits`, 검색)와 실제 API 측정이 끝나야 한다.

## 남은 한계와 할 일

1. 사람이 `guard.leak_hits`와 `retrieval.py`의 함수를 쓰고 `handwritten` 표시를 지운다. 그 뒤 AI가 리뷰한다.
2. API 키로 `scripts/measure_broadcast.py`와 `scripts/run_eval.py`를 돌려 NFR2, NFR3, 누설률 표를 채운다.
3. u4~u6 변경분은 커밋하지 않았다.
