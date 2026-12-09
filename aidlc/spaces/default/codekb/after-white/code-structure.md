# 코드 구조

## 디렉터리
```
schema.sql                 DDL
pyproject.toml             패키지·의존성·pytest 설정
src/afterwhite/            __init__(빈 파일), canon, persona, checks, world, llm, broadcast
scripts/run_eval.py        평가 CLI
seed/                      canon.json, personas.json, eval_love.json
tests/                     test_*.py 4개, fixtures/ CLI 원문 3개
docs/units.md              bolt 계획
EXPERIMENTS.md, README.md, CLAUDE.md
```

## 파일 분류
| 파일 | 분류 |
|---|---|
| `canon.py` | Model + 공개 범위 규칙 |
| `persona.py` | Service (프롬프트 조립) |
| `broadcast.py` | Service (방송 반응 오케스트레이션) |
| `checks.py` | Utility (검증기) |
| `world.py` | Model + 일관성 규칙 |
| `llm.py` | 외부 통합 어댑터 |
| `run_eval.py` | Handler (CLI) |
| `schema.sql` | Model/Migration |
| `seed/*.json` | Configuration/데이터 기준 |

## 코드 패턴
- `@dataclass`(일부 `frozen`)와 순수 함수 중심.
- `Protocol` 기반 백엔드 교체, 선택 의존성은 생성자 안에서 지연 import.
- CLI 백엔드 4종은 `_run_cli`를 공유하고, 줄 파서는 백엔드별 함수.
- 비동기 제너레이터 파이프라인 (`stream` → `split_messages_stream` → `react`).
- 명세 검증은 로딩 시 `ValueError`로 즉시 실패.

## 재사용 경계
외부 파이프라인(beauty selection 등)과 맞춰볼 때의 기준이다. 상대 코드를 보지 못했으므로 AFTER WHITE 쪽 결합도만 적는다.

| 부분 | 도메인 결합 | 판단 |
|---|---|---|
| `llm.py` (`Backend`, API·CLI 어댑터, `_run_cli`, `FakeBackend`) | 낮음 (CLI 지시 문구만 캐릭터용) | 그대로 유지할 기반 |
| `broadcast.split_messages_stream` | 낮음 | 일반 유틸. 사람이 손으로 쓰는 대상 |
| `broadcast.react`, `ReactionResult` | 중간 | 뼈대는 "조립→생성→분할→검사". 단계 삽입 필요 |
| `broadcast.spoiler_hits` | 높음 | 교체 예정. 사람이 손으로 쓰는 대상 |
| `canon.py` | 중간 | "순번 기준 공개 범위" 패턴은 일반적, 필드는 IP 전용 |
| `persona.py`, `checks.py`, `world.py` | 높음 | IP 전용. 외부에서 가져올 것 없음 |
| `run_eval.py` | 중간 | 백엔드 선택·JSONL 기록 틀은 일반적, 케이스 형식은 전용 |
| `schema.sql`의 `chunks`, `eval_runs`, `eval_results` | 낮음 | 검색·평가 파이프라인과 맞춰볼 접점 |

## 사람이 먼저 손으로 쓰는 핵심 함수
| 함수 | 현재 상태 |
|---|---|
| 공개 범위 검색 SQL | 없음 (`schema.sql:101-105` 주석만) |
| 병렬 검색 | 없음 |
| 스트림 분할 | `broadcast.py:42-52` 있음 |
| RRF | 없음 |
| 스포일러 검사 | `broadcast.py:55-73` 핵심어 버전 있음 |

AI는 이 함수들을 대신 쓰지 않고 리뷰만 한다.
