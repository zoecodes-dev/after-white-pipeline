# 기술 스택

## 언어와 런타임
| 항목 | 버전 | 용도 |
|---|---|---|
| Python | `>=3.11` | 전체 코드, `asyncio` |
| SQL | PostgreSQL 16 (`schema.sql` 주석) | 스키마. 연결 코드 없음 |
| pgvector (확장) | HNSW 사용. README는 `iterative_scan`용 0.8 이상 언급 | 벡터 검색 계획 |

## 라이브러리
| 이름 | 버전 하한 | 선택 그룹 | 사용 여부 |
|---|---|---|---|
| anthropic | 0.40 | `llm` | `AnthropicAPIBackend` |
| openai | 1.60 | `llm` | `OpenAIAPIBackend` |
| google-genai | 1.0 | `llm` | `GeminiAPIBackend` |
| psycopg[binary] | 3.2 | `db` | 미사용 |
| pgvector (Python) | 0.3 | `db` | 미사용 |
| pytest | 8 | `dev` | 테스트 |

필수 의존성은 0개다. 설치된 실제 버전은 확인하지 않았다.

## 외부 도구
`claude`, `codex`, `gemini`, `agy` CLI. 본인 계정 로그인으로 쓰는 평가 전용 도구다.

## 빌드와 도구
- 패키지: `pyproject.toml` (프로젝트명 `afterwhite-memory`, 0.6.0), pip 편집 설치
- 린터·포매터·타입 검사·커버리지·CI: 없음
- 컨테이너·IaC·배포 구성: 없음

## 미정 항목
- 임베딩 모델 (스키마는 1024차원 고정, 의존성에 임베딩 전용 라이브러리 없음)
- 웹 서버·SSE 프레임워크
- 큐 구현
- 배포 대상
