# 코드 요약: u6-report (bolt 7)

## 결과

평가 결과를 표로 뽑는 도구를 만들고, 평가에 방송 게이트를 연결하고, README를 현재 설계에 맞췄다. 실제 모델은 부르지 않았다.

```bash
EVAL_DATABASE_URL=... python scripts/report.py --out runs/report.md
```

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 파일 | `src/afterwhite/report.py`, `scripts/report.py`, `tests/test_report.py` |
| 수정 | `evaluation.py`, `run_eval.py`, `measure_broadcast.py`, `tests/test_evaluation.py`, `tests/test_server.py`, `README.md`, `EXPERIMENTS.md`(요약, #14) |

## 계획과 다른 점

- 표는 모델별 합산이 아니라 평가 실행마다 한 줄이다(설정이 섞이지 않게).
- 계약 C5의 정본 위반률, 전송 누설, 드리프트, 판정 토큰 열을 함께 넣었다.
- `hybrid` 실행은 검색 실패 사례를 비교에서 뺀다. 전송 누설은 빼지 않는다.
- `run_eval.py`는 임베더가 `bge-m3`면 게이트에 로컬 임베더를 넘긴다.
- 기존 시험의 가짜 `react`에 `gate=None` 인자를 더했다.

## 검토 지적 수정 (Step 9~13)

- `gate`가 `full`이 아니면 누설률 칸에 `낱말 대조만`. `full`은 `leak_hits`가 있고 로컬 `bge-m3`를 쓴 실행만.
- 방송 지연의 `first_message`에 못 보낸 건수를 함께 적고, 있으면 목표와 바로 비교하지 말라고 표시.
- 검색 실패로 뺀 사례의 누설·미판정, 예정 사례 수(`3/20`), 비용 기록 없는 건수를 표시.
- README의 "페르소나 챗봇"을 버블형 방송 설명으로 교체.

## 시험 결과

DB 포함 586 passed, 25 skipped. DB 없이 526 passed, 85 skipped(2026-12-09).

## 남은 한계

- README의 실행 명령은 직접 돌려 보지 않았다.
- 평가 화면의 "누설" 목록과 JSONL `leaks`에 `secret_hint`, `personal_info` 같은 차단 사유도 섞인다.
- 드리프트 도중에 멈춘 실행에서 시작 전인 멤버는 표에 잡히지 않는다.
- `canon.py` 주석 두 곳에 "챗봇" 표현이 남아 있다.
- 실제 수치(누설률, 지연, 비용)는 아직 없다.
