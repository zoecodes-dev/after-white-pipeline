## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 브리프에 지정 없음
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | scripts/draft_conti.py > main()의 Guard 생성 | 스크립트가 `Guard`를 로컬 임베더 없이 만든다. 서버는 bge-m3일 때 `local_embedder`를 넘긴다(server.py). 사람이 `leak_hits`를 써도 콘티 검사는 계속 낱말 대조만 한다. ADR-010은 숨은 사실 대조를 코드와 로컬 임베딩이 한다고 정했다. 지금 seed에서 마지막 편 기준 숨은 사실 9개 중 낱말 대조에 걸리는 것은 2개뿐이다. 나머지를 담은 초안은 판정 모델에 전달되고 "통과"가 될 수 있다. 코드 요약의 "남은 한계"에 적혀 있지만, 계획의 문구는 `leak_hits`만 쓰면 해결되는 것처럼 읽힌다. | 스크립트에서 서버와 같은 규칙(bge-m3만)으로 로컬 임베더를 넘긴다. 이번에 넘기지 않기로 하면, `leak_hits`를 쓴 뒤에 연결할 일로 코드 요약에 남긴다. | New |
| R-02 | Minor | scripts/draft_conti.py > 결과 파일의 "검사 범위" 줄 | 파일에는 "공개 전 내용 언급"을 본다고만 적힌다. `leak_hits`가 없거나 임베더가 없으면 실제로는 정해진 낱말 몇 개만 본다. 파일만 보는 사람은 "통과"를 숨은 내용이 없다는 뜻으로 읽을 수 있다. | 검사가 낱말 수준일 때는 그 사실을 결과 파일에 적는다. | New |
| R-03 | Minor | src/afterwhite/production.py > draft_conti()의 route, write | 판정 호출이 실패하면 `unjudged`가 되어 멀쩡한 초안을 버리고 다시 쓴다. 판정 백엔드 장애 때는 쓰기와 판정을 3번씩 부른다. 재작성 중 쓰기 호출이 실패하거나 빈 답이 오면 예외로 끝나고, 앞에서 만든 초안은 파일에 남지 않는다. | `unjudged`는 같은 초안을 다시 판정하거나 바로 끝낸다. 쓰기 실패 때는 마지막 초안을 남긴다. 지금 동작을 유지하려면 코드 요약의 "남은 한계"에 적는다. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `.venv/bin/python -m pytest -q` | 503 passed, 82 skipped | 코드 요약에 적힌 결과와 같다. 건너뛴 시험은 확인하지 못했다. |
| `.venv/bin/python -m pytest -q tests/test_production.py tests/test_guard.py` | 133 passed, 11 skipped | 이 단위의 시험 명령이 통과한다. 커버리지 하한은 없다. |
| 숨은 사실의 낱말 대조 개수 확인(모델 호출 없음) | 9개 중 2개가 걸림 | 첫 번째 지적의 근거다. |

### Summary

허용 목록 프롬프트, 재작성 2회 상한, 위반 종류만 전달, 방송 경로 분리는 설계(ProductionAgent, ADR-010, C4)와 맞고 시험도 통과한다. 승인 전에 볼 것은 콘티의 숨은 내용 대조가 약하고, 스크립트에 임베더가 연결되지 않아 `leak_hits`를 써도 그대로라는 점이다.
