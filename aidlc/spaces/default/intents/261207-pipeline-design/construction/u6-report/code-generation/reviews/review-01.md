## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/afterwhite/report.py > summarize, `모델 누설률` | 지금 상태(`leak_hits` 미작성, 게이트 `keyword`)에서는 숨은 내용을 핵심어 몇 개로만 대조하는데, 품질 표에는 `0/1 (0.0%)`처럼 단서 없이 찍힌다(직접 실행해 확인). `게이트` 열은 설정 표에 따로 있고 설명은 맨 아래 주석뿐이라, 품질 표만 옮기면 "누설 0%"로 읽힌다. | 게이트가 `full`이 아니면 누설 칸 자체에 `낱말 대조만`을 붙이거나 `확정 못 함`으로 적고, 그 경우의 시험을 더한다. | New |
| R-02 | Major | scripts/measure_broadcast.py > report, `first_message` | 첫 메시지를 못 보낸 실행(timeout, error, 전부 차단)은 p50/p95에서 빠진다. 1건 전송(1000ms), 2건 timeout을 넣으면 `first_message: p50 1000.0ms, p95 1000.0ms (1건)`으로 나와 NFR2 목표를 만족해 보인다. 첫 조각 제한이 6초라 가장 느린 실행일수록 빠진다. 윗줄의 상태 합계는 답장 순위를 가리지 않는다. | `first_message` 줄에 순위 0 전체 건수와 첫 메시지를 못 보낸 건수를 함께 적는다(예: `1/3건, 미전송 2`). 미전송이 있으면 목표와 바로 비교하지 않게 표시하고 시험을 더한다. | New |
| R-03 | Minor | src/afterwhite/report.py > summarize, hybrid 제외 처리 | 검색 실패로 제외한 사례의 누설 미판정은 세지 않는다. 판정 0 한 건과 제외된 미판정 한 건이면 `0/1 (0.0%)`가 나온다(확인). "누설 미판정이 1건이라도 있으면 0이라고 쓰지 않는다"는 C5와 어긋난다. 또 남은 사례에 누설이 있으면 제외한 사례의 누설은 칸에 전혀 안 나온다(제외 1건을 합치면 2/3인데 `1/2`). | 제외한 사례의 누설과 미판정을 항상 칸에 덧붙인다. | New |
| R-04 | Minor | scripts/run_eval.py > main, `config["gate"]` | `--embedder openai`로 돌리면 게이트에 로컬 임베더를 넘기지 않아 의미 대조를 안 하는데, `leak_hits`를 쓴 뒤에는 `full`로 저장된다. code-summary는 DB 없는 실행만 한계로 적었고, 표에 실리는 것은 DB를 쓴 실행이다. | 의미 대조를 실제로 한 때만 `full`로 적거나, 표의 주석과 누설 칸에 임베더 조건을 밝힌다. | New |
| R-05 | Minor | src/afterwhite/report.py > NOTES, `모델 누설률`·`전송 누설` | 두 칸은 시나리오 사례만 센다. 드리프트 250턴의 생성과 통과 메시지는 누설 기록이 없고 차단 내역도 버려진다(`run_drift`). 긴 대화에서 샌 것은 표에 보이지 않는다. | 주석에 "드리프트 턴은 누설 집계에 없음"을 적거나 드리프트의 차단·누설 건수를 남긴다. | New |
| R-06 | Minor | src/afterwhite/report.py > summarize, `총비용`·`사례` | 사용량을 못 받은 호출은 행이 없어 총비용에서 조용히 빠진다(드리프트는 한 턴만 없어도 그 멤버 50턴 전체). 중간에 멈춘 실행도 `사례` 수만 줄 뿐 미완료 표시 없이 비율과 `0건`이 나온다. | 총비용에 빠진 건수를 적고, 설정에 예정 사례 수를 저장해 `3/20`처럼 보인다. | New |
| R-07 | Minor | README.md > 첫 소개 목록, `페르소나 챗봇` | "멤버 다섯 명이 팬과 대화한다"는 1:1 챗봇으로 읽혀, 버블형 방송이라는 프로젝트 기준과 다르다. 프로젝트 문서의 첫 화면이다. | 멤버가 모두에게 보내고 고른 답장에 공개로 반응한다는 설명으로 바꾼다(code-summary에 남은 한계로 이미 적혀 있어 사람이 결정). | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `DATABASE_URL=... .venv/bin/python -m pytest -q` | 576 passed, 25 skipped (6.07s) | code-summary의 DB 포함 수치와 같다. DB 없는 수치는 다시 돌리지 않았다. |
| 가짜 행으로 `report.summarize`, `measure_broadcast.report` 호출 | 위 표의 출력 재현 | 두 Major와 첫 번째 Minor의 근거다. 실제 모델은 부르지 않았다. |

### Summary

표의 집계와 C5 지표 이름, 평가의 게이트 연결은 구현 가능한 수준으로 맞는다. 다만 실측 수치를 지원 문서에 싣기 전에 두 가지는 고치는 것이 좋다. 낱말 대조만 한 누설 0%와, timeout을 뺀 첫 메시지 지연은 실제보다 좋아 보인다. Major가 2건이라 기준상 READY다. `guard.leak_hits`와 `retrieval.py` 본문은 사람 몫이라 평가하지 않았다.
