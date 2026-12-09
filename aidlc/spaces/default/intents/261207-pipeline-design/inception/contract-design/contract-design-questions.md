# 계약 설계 질문

## Q1. [개발] SSE 서버에 쓸 HTTP 도구

외부에 여는 API는 답장 접수(POST)와 방송 구독(SSE) 둘입니다. 지금 의존성에는 HTTP 서버가 없습니다.

A. Starlette + uvicorn: 작고, 입력 검사는 직접 몇 줄 (권장)
B. FastAPI + uvicorn: 입력 검사와 API 문서가 자동, 의존성이 더 큼
C. aiohttp
D. 표준 라이브러리 asyncio로 직접: 의존성 없음, HTTP 해석을 직접 짜야 함
X. Other (please specify)

[Answer]: B (FastAPI + uvicorn, 전송은 SSE). 답하기 전 질문: "실제 라이브 스트리밍에 뭐가 가장 좋은데?"
