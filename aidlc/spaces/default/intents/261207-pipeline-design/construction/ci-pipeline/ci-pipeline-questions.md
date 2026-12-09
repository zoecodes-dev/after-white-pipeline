# CI 파이프라인 질문

저장소에 이미 있는 `.github/workflows/test.yml`과 org.md의 브랜치 기본값에서 추정한 가정을 먼저 확인받는다.

## Q1. [릴리스] CI 도구와 브랜치 전략

이미 GitHub Actions로 `pytest -q`를 push·pull_request마다 돌리고 있다. 이 구성을 유지하고 `main` 중심 trunk 방식으로 갈까?

- A. 유지한다 (GitHub Actions, `main` 단일 통합 브랜치, 작업 브랜치는 PR로 합친다)
- B. 다른 도구나 브랜치 전략으로 바꾼다
- X. Other (please specify)

[Answer]: A

## Q2. [품질] 병합 전에 막아야 할 검사

빌드·테스트 단계에서 확인한 결과를 CI가 그대로 강제할지 정한다. 사람이 직접 쓰는 함수(`leak_hits`, 검색 4종)의 테스트 25건은 구현 전까지 건너뛴다.

- A. import 검사 + `pytest -q`(DB 서비스 포함)를 필수로 하고, `DATABASE_URL`이 없으면 DB 테스트를 건너뛰지 않고 실패시킨다. 건너뛴 건수는 로그에 남긴다
- B. `pytest -q`만 유지한다 (현재 상태)
- X. Other (please specify)

[Answer]: A

## Q3. [릴리스] 산출물 저장소와 배포

배포는 이 계획 밖(bolt 8)이다. CI에서 패키지·이미지를 올릴 저장소가 필요할까?

- A. 필요 없다. 배포 파이프라인은 bolt 8에서 정한다. 실제 API 키와 로컬 모델은 CI에 넣지 않는다
- B. 컨테이너 이미지나 패키지 저장소를 지금 정한다
- X. Other (please specify)

[Answer]: A

## Assumptions & Open Questions

- [assumption] 실제 모델 호출(NFR2·NFR3 측정)은 사람이 로컬에서 돌리며 CI 범위가 아니다.
- [assumption] 린터·타입 검사 도구는 아직 저장소에 설정이 없어 이번에 추가하지 않는다.

## Assumption Confirmation

- A. Accept assumptions
- B. Convert to follow-up questions

[Answer]: A. Accept assumptions
