# 코드 품질 평가

## 요약
| 항목 | 평가 |
|---|---|
| 이름 명확성 | 좋음 |
| 함수 크기 | 좋음 (`system_card`, `check`는 김) |
| 오류 처리 | 보통 |
| 테스트 | 구현 범위는 좋음 |
| 중복 | 좋음 (분할 정규식 1건) |
| 죽은 코드 | 보통 |

## 테스트
- `tests/` 4개 파일, 정적 계산 96케이스. 이번 스캔에서는 실행하지 않았다.
- 강점: 모든 멤버 × 공개 시점 0~8의 누설 검사, 명세의 좋은 예·나쁜 예를 정답지로 사용, 실제 CLI 출력 픽스처, 가짜 클라이언트 주입.
- 공백: `AnthropicAPIBackend`(클라이언트 주입 불가), `run_eval.py` 본문, `schema.sql`, 백엔드 타임아웃, `/`가 본문에 섞인 입력.
- `test_prompt_never_contains_hidden_facts`는 사실 문장 완전 일치만 본다. 바꿔 말한 누설은 못 잡는다.
- 약화 금지: `test_no_production_terms_in_prompt`, `test_prompt_never_contains_hidden_facts`.
- 커버리지 설정, 린터, CI는 없다.

## 기술 부채
| 우선 | 내용 | 위치 |
|---|---|---|
| 높음 | 스포일러 검사가 하드코딩 핵심어. 암시형 거절을 못 잡는다 (`EXPERIMENTS.md` #6) | `broadcast.py:55-73` |
| 높음 | 위드 답장이 길이 제한·위기 분리·개인정보 처리 없이 프롬프트에 들어간다 | `broadcast.py:76-81` |
| 높음 | 검색 SQL 도입 시 지식 한계·`superseded_by` 필터 누락 위험 | `schema.sql:101-105`, `persona.py:44-53` |
| 중간 | 관계·버릇 명세에 `reveal_after_seq`가 없다. 제작 전용 표시만 있고 공개 시점별 필터는 못 한다 | `persona.py:63-68` |
| 중간 | 말투 위반은 전송 후 기록만 한다 | `broadcast.py:101-102` |
| 중간 | 백엔드 실패 1건이 평가 전체를 중단, `raw_log` 닫지 않음 | `run_eval.py:52-86` |
| 중간 | codex 호출에 샌드박스 플래그를 명시하지 않는다 | `llm.py:164-172` |
| 낮음 | 미사용 인자(`spoiler_hits`, `checks.split_messages`), 미사용 `canon.statements` | |
| 낮음 | 분할 정규식 중복 | `broadcast.py:19`, `checks.py:31` |
| 낮음 | `llm.py` docstring "세 가지"와 `CLAUDE.md` "6종"이 실제 백엔드 수(7종 + Fake)와 다르다 | |

## 문서와 구현의 차이
README·`docs/units.md`에는 있으나 코드에 없는 것.

- 정본 DB 적재, 청크 임베딩, 하이브리드 검색, `iterative_scan`, 인덱스 유무 비교
- 사실 버전 관리(`superseded_by`)의 동작
- 팬 메모리 저장·회상·최근성, 오래된 대화 요약
- 검색 병렬화, 쿼리 임베딩 캐시 (프롬프트 캐시는 Anthropic 백엔드에만 설정)
- 50턴 드리프트, LLM 판정, "전부 넣기" 비교, p50/p95·비용 집계
- 제작 에이전트, 답장 큐·SSE, 배포
- README "다음 단계"의 2번(카드 조립)은 이미 구현됨. "구성" 목록에는 `llm`, `broadcast`, `scripts`가 빠져 있다

`docs/units.md` bolt 1(실제 CLI 연결)은 `EXPERIMENTS.md` #3, #4, #6 기록상 확인됐다 (Gemini는 `agy`로 대체).

## 좋은 패턴
공개 범위를 데이터에 두고 순수 함수로 필터, 백엔드 프로토콜, CLI 실패를 stderr와 함께 노출, 설계 변경의 실험 기록.
