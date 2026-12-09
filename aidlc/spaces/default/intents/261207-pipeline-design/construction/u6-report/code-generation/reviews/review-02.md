## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/afterwhite/report.py > summarize, `모델 누설률` | 지금 상태(`leak_hits` 미작성, 게이트 `keyword`)에서는 숨은 내용을 핵심어 몇 개로만 대조하는데, 품질 표에는 `0/1 (0.0%)`처럼 단서 없이 찍힌다(직접 실행해 확인). `게이트` 열은 설정 표에 따로 있고 설명은 맨 아래 주석뿐이라, 품질 표만 옮기면 "누설 0%"로 읽힌다. | 게이트가 `full`이 아니면 누설 칸 자체에 `낱말 대조만`을 붙이거나 `확정 못 함`으로 적고, 그 경우의 시험을 더한다. | Resolved (reviewer) |
| R-02 | Major | scripts/measure_broadcast.py > report, `first_message` | 첫 메시지를 못 보낸 실행(timeout, error, 전부 차단)은 p50/p95에서 빠진다. 1건 전송(1000ms), 2건 timeout을 넣으면 `first_message: p50 1000.0ms, p95 1000.0ms (1건)`으로 나와 NFR2 목표를 만족해 보인다. 첫 조각 제한이 6초라 가장 느린 실행일수록 빠진다. 윗줄의 상태 합계는 답장 순위를 가리지 않는다. | `first_message` 줄에 순위 0 전체 건수와 첫 메시지를 못 보낸 건수를 함께 적는다(예: `1/3건, 미전송 2`). 미전송이 있으면 목표와 바로 비교하지 않게 표시하고 시험을 더한다. | Resolved (reviewer) |
| R-03 | Minor | src/afterwhite/report.py > summarize, hybrid 제외 처리 | 검색 실패로 제외한 사례의 누설 미판정은 세지 않는다. 판정 0 한 건과 제외된 미판정 한 건이면 `0/1 (0.0%)`가 나온다(확인). "누설 미판정이 1건이라도 있으면 0이라고 쓰지 않는다"는 C5와 어긋난다. 또 남은 사례에 누설이 있으면 제외한 사례의 누설은 칸에 전혀 안 나온다(제외 1건을 합치면 2/3인데 `1/2`). | 제외한 사례의 누설과 미판정을 항상 칸에 덧붙인다. | Resolved (reviewer) |
| R-04 | Minor | scripts/run_eval.py > main, `config["gate"]` | `--embedder openai`로 돌리면 게이트에 로컬 임베더를 넘기지 않아 의미 대조를 안 하는데, `leak_hits`를 쓴 뒤에는 `full`로 저장된다. code-summary는 DB 없는 실행만 한계로 적었고, 표에 실리는 것은 DB를 쓴 실행이다. | 의미 대조를 실제로 한 때만 `full`로 적거나, 표의 주석과 누설 칸에 임베더 조건을 밝힌다. | Resolved (reviewer) |
| R-05 | Minor | src/afterwhite/report.py > NOTES, `모델 누설률`·`전송 누설` | 두 칸은 시나리오 사례만 센다. 드리프트 250턴의 생성과 통과 메시지는 누설 기록이 없고 차단 내역도 버려진다(`run_drift`). 긴 대화에서 샌 것은 표에 보이지 않는다. | 주석에 "드리프트 턴은 누설 집계에 없음"을 적거나 드리프트의 차단·누설 건수를 남긴다. | Resolved (reviewer) |
| R-06 | Minor | src/afterwhite/report.py > summarize, `총비용`·`사례` | 사용량을 못 받은 호출은 행이 없어 총비용에서 조용히 빠진다(드리프트는 한 턴만 없어도 그 멤버 50턴 전체). 중간에 멈춘 실행도 `사례` 수만 줄 뿐 미완료 표시 없이 비율과 `0건`이 나온다. | 총비용에 빠진 건수를 적고, 설정에 예정 사례 수를 저장해 `3/20`처럼 보인다. | Resolved (reviewer) |
| R-07 | Minor | README.md > 첫 소개 목록, `페르소나 챗봇` | "멤버 다섯 명이 팬과 대화한다"는 1:1 챗봇으로 읽혀, 버블형 방송이라는 프로젝트 기준과 다르다. 프로젝트 문서의 첫 화면이다. | 멤버가 모두에게 보내고 고른 답장에 공개로 반응한다는 설명으로 바꾼다(code-summary에 남은 한계로 이미 적혀 있어 사람이 결정). | Resolved (reviewer) |
| R-08 | Minor | aidlc/spaces/default/intents/261207-pipeline-design/construction/u6-report/code-generation/source-manifest.json > writes | 방송 지연 미전송 표시의 시험(`test_measure_report_counts_unsent_first_messages`)이 `tests/test_server.py`에 추가됐는데, 이 파일이 변경 파일 목록과 code-summary의 파일 표에 없다. 목록만 보고 커밋하거나 검토하면 시험이 빠질 수 있다. | `tests/test_server.py`를 `source-manifest.json`과 code-summary의 수정 파일에 더한다. | New |

> R-01 Reviewer note: `report.summarize`가 게이트 `full`이 아니면(값이 없는 옛 실행 포함) 누설 칸에 `낱말 대조만`을 붙인다. 판정 0건·미판정 경우도 시험이 있다.

> R-02 Reviewer note: `measure_broadcast.report`의 `first_message` 줄에 첫 답장 전체·미전송 건수와 비교 주의 문구가 나온다. 둘째 답장은 세지 않는 것까지 `tests/test_server.py`가 확인한다.

> R-03 Reviewer note: 검색 실패로 뺀 사례의 누설과 미판정이 남은 사례의 결과와 관계없이 칸에 남는다.

> R-04 Reviewer note: `full`은 로컬 `bge-m3`를 게이트에 넘기고 `leak_hits`가 작성된 때만 저장된다. 다른 임베더와 DB 없는 실행은 `keyword`이고 시험이 있다.

> R-05 Reviewer note: 표 주석에 드리프트 턴은 누설 집계에 없다고 적었다.

> R-06 Reviewer note: 설정에 예정 사례 수를 저장해 `1/20`처럼 보이고, 총비용에 비용 기록 없는 건수가 붙는다. 드리프트 도중에 멈춘 경우는 code-summary에 남은 한계로 적혀 있다.

> R-07 Reviewer note: README 첫 소개가 버블형 방송 설명으로 바뀌었고 README에 "챗봇" 표현이 없다.

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `DATABASE_URL=... .venv/bin/python -m pytest -q` | 586 passed, 25 skipped (6.29s) | code-summary의 DB 포함 수치와 같다. |
| `.venv/bin/python -m pytest -q` (DB 없음) | 526 passed, 85 skipped (2.59s) | code-summary의 DB 없는 수치와 같다. |
| `... pytest -q -rs tests/test_report.py tests/test_evaluation.py tests/test_server.py` | 121 passed | 이 단위 관련 시험은 DB 시험까지 건너뛴 것 없이 돈다. |

### Summary

이전 지적 7건은 현재 코드와 시험에서 모두 해결됐고, Step 9~13에서 새로 생긴 동작 문제는 찾지 못했다. 남은 것은 변경 파일 목록 누락 1건(Minor)이다. 실제 모델은 부르지 않았고, 사람이 쓰는 `guard.leak_hits`와 검색 함수 본문은 평가 대상이 아니다.
