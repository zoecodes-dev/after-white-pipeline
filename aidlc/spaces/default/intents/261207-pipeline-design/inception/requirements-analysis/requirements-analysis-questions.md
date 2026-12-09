# 요구사항 분석 질문

## Q1. [제품] 이번 작업(aidlc 흐름)의 코드 생성 범위

계획 끝에 코드 생성·테스트·CI가 있습니다. `docs/units.md`의 bolt는 12/24까지 이어집니다.

A. 파이프라인 뼈대까지: 단계별 인터페이스와 끝에서 끝까지 도는 얇은 경로. 각 bolt 구현은 이후에 따로
B. 뼈대 + bolt 2(정본 DB 적재·임베딩·검색)까지 구현
C. bolt 2~7 전부 이 흐름에서 구현
D. 코드는 만들지 않고 설계까지만
X. Other (please specify)

[Answer]: C

## Q2. [제품] 시간이 모자라면 포트폴리오에서 가장 먼저 지킬 것

순서에 따라 설계의 깊이와 bolt 우선순위가 달라집니다.

A. 스포일러 누설 방지와 그 측정 (누설률, 거절 정확도)
B. 검색 품질 비교 (하이브리드 검색 vs "정본 전부 넣기" 기준선)
C. 실시간 방송 (답장 선택, 메시지 단위 전송, 첫 메시지 지연)
D. 제작 에이전트 (콘티 초안과 정본 위반 검사)
X. Other (please specify)

[Answer]: C

## Q3. [제품] 지원 공고에 파이프라인 도구 요구가 있는지

beauty selection 과제는 LangGraph를 썼습니다. 지금 AFTER WHITE는 순수 `asyncio`입니다.

A. 공고에 LangGraph(또는 에이전트 프레임워크) 언급이 있어 보여줘야 함
B. 언급은 없지만 일부(예: 제작 에이전트)에 써서 보여주고 싶음
C. 필요 없음. 표준 라이브러리 위주로 작게 유지
D. 설계 단계에서 비교해 보고 결정
X. Other (please specify)

[Answer]: D (확인 결과 LangGraph·LangChain·에이전트 프레임워크 언급 없음)

## Q4. [개발] 임베딩 모델

`schema.sql`은 벡터 1024차원으로 고정돼 있고 모델은 정해지지 않았습니다.

A. 로컬 오픈 모델 (예: `bge-m3`, 1024차원, 호출 비용 없음)
B. API 임베딩 (OpenAI, Gemini, Voyage 중 하나)
C. 둘 다 붙여 검색 품질을 비교
D. 설계 단계에서 추천해 주면 결정
X. Other (please specify)

[Answer]: C

## Q5. [운영] 쓸 수 있는 API 키와 예산

배포와 최종 모델 비교는 API 키 백엔드가 필요합니다(구독 로그인 CLI는 본인 테스트 전용).

A. Anthropic, OpenAI, Gemini 중 하나의 키가 있고 예산은 월 2만 원 안팎
B. 둘 이상의 키가 있고 월 5만 원 이상 가능
C. 키가 아직 없지만 발급 예정
D. 비용 0원 우선 (무료 한도만)
X. Other (please specify)

[Answer]: A

## Q6. [운영] 데모 배포 형태 (bolt 8)

지원 담당자가 무엇을 보게 되는지 정합니다.

A. 방송 화면이 있는 간단한 웹 페이지 + SSE API (공개 URL)
B. SSE API만 배포하고 README에 호출 예시와 녹화 영상
C. 배포 없이 로컬 실행 방법과 녹화 영상
D. 나중에 결정
X. Other (please specify)

[Answer]: A

## Q7. [운영] 가진 API 키의 회사

Q4에서 로컬과 API 임베딩을 모두 비교하기로 했고 Q5에서 키는 하나입니다. Anthropic에는 임베딩 API가 없어서 확인이 필요합니다.

A. OpenAI (생성과 임베딩 모두 가능)
B. Gemini (생성과 임베딩 모두 가능)
C. Anthropic (임베딩용 키를 하나 더 발급, 예: Voyage 무료 한도)
D. Anthropic (API 임베딩 비교는 빼고 로컬 모델만)
X. Other (please specify)

[Answer]: A
