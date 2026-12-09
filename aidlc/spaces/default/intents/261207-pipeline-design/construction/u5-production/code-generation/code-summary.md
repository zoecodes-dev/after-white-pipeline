# 코드 요약: u5-production (bolt 6)

## 결과

2단계 콘티 초안을 쓰고, 정본 위반을 검사해 최대 2번 다시 쓰는 흐름(LangGraph)과 실행 스크립트를 만들었다. 실제 모델은 부르지 않았다.

```bash
python scripts/draft_conti.py --backend claude --model sonnet [--member hanbi]
```

## 만들거나 바꾼 파일

| 구분 | 파일 |
|---|---|
| 새 파일 | `src/afterwhite/production.py`, `scripts/draft_conti.py`, `tests/test_production.py` |
| 수정 | `pyproject.toml`(`production` extra), `.github/workflows/test.yml`, `guard.py`(콘티 모드 판정 지시), `tests/test_guard.py`, `EXPERIMENTS.md`(#13) |

## 계획과 다른 점

- `guard.py`: 팬 메시지용 판정 지시를 콘티에 쓰면 새 장면이 모두 모순이 되어, 콘티 모드 지시를 나눴다.
- API 백엔드의 출력 상한을 스크립트에서 4000으로 올렸다.
- 빈 초안은 `RuntimeError`.
- 시험은 약 8개 계획보다 늘었다(스크립트, 빈 초안).
- 경로 분리 시험은 처음부터 통과했다.

## 시험 결과

DB 없이 전체 503 passed, 82 skipped(2026-12-09).

## 남은 한계

- 제작 규칙(복선, 금지 사항)을 지켰는지는 사람이 확인한다(ADR-010).
- `leak_hits`를 쓰기 전에는 대조가 낱말 수준이고, 스크립트의 `Guard`에는 로컬 임베더가 없다.
- 초안과 판정에 같은 모델을 쓴다.
- codex·gemini·agy 백엔드는 "대사만 쓴다"는 지시가 붙어 콘티에 맞지 않는다.
- 실제 모델로 통과율을 재지 않았다.
