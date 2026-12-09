# CI 구성

**Collaborator:** aidlc-pipeline-deploy-agent

CI는 GitHub Actions 한 개 워크플로(`.github/workflows/test.yml`)로 유지한다. 근거는 `build-and-test-summary.md`의 빌드·테스트 명령과 `ci-pipeline-questions.md`의 Q1~Q3 답이다.

## 구성 요약

| 항목 | 값 |
|---|---|
| 도구 | GitHub Actions (`[desc]` 기존 test.yml) |
| 트리거 | `push`, `pull_request` |
| 브랜치 전략 | 트렁크 방식, 통합 브랜치 `main`, 작업 브랜치는 PR로 합침 (org.md 기본값, Q1 A) |
| 러너 | `ubuntu-latest`, Python 3.12 |
| DB | `pgvector/pgvector:pg16` 서비스, 일회용 DB, trust 인증은 CI 안에서만 사용 |
| 설치 | `pip install -e ".[dev,db,llm,server,production]"` |
| 권한 | `contents: read`만 |

## 단계

1. `python -m compileall -q src scripts`: 구문·import 오류를 먼저 잡는다. (이번에 추가)
2. `pytest -q -rs`: 전체 테스트. 건너뛴 테스트와 사유를 로그에 남긴다. (`-rs` 이번에 추가)

## 넣지 않은 것

- 실제 API 키, 구독 CLI 백엔드, 로컬 모델(`local` extra): 비밀·비용·재현성 때문에 제외한다. 모델 호출 측정(NFR2, NFR3)은 사람이 로컬에서 돌린다.
- 산출물 저장소(이미지·패키지): 배포는 이 계획 밖이다(bolt 8). (Q3 A)
- 린터·타입 검사: 저장소에 설정이 없어 이번에 추가하지 않는다. [assumption]

## 사람이 쓰는 함수의 테스트

`leak_hits`(11건)와 `retrieval.py` 검색 4종(14건)의 테스트 25건은 구현 전까지 건너뛰어 로그에 `SKIPPED`로 보인다. 구현 후에는 건너뜀이 없어야 하며, `quality-gates.md`가 이를 게이트로 둔다.

## 근거 산출물

- code-summary: 각 unit의 `code-generation/code-summary.md`가 정한 설치 extra와 실행 대상(`src`, `scripts`)
- build-and-test-summary: 빌드·테스트 명령과 결과 매트릭스
- build-test-results: `test-results.md`의 586 통과, 25 건너뜀

## Sources

- [desc] 기존 `.github/workflows/test.yml`
- [Q1] CI 도구와 브랜치 전략 A
- [Q2] 병합 전 검사 A
- [Q3] 산출물 저장소 A
- [memory:M1] org.md Way of Working: 통합 브랜치 main, 트렁크 방식

## Assumptions & Open Questions

- 린터·타입 검사 도구는 아직 없어 CI에 넣지 않는다.
- 실제 모델 호출 측정은 CI 범위 밖이다.
