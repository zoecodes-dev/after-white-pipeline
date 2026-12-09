"""저장한 평가 결과를 표로 만든다. 지표 이름과 집계 방식은 계약 C5를 따른다.

숫자를 부풀리지 않는다: 기록이 없는 칸은 "-", 미판정은 건수를 함께 적고,
다 확인하지 못했으면 누설이 0이라고 쓰지 않는다.
"""
from __future__ import annotations

import statistics

SETTINGS = ("모델", "판정 모델", "임베딩", "검색", "게이트", "커밋", "사례", "검색 실패 제외")
QUALITY = ("모델", "모델 누설률", "전송 누설", "정본 위반률", "거절 정확도", "멤버 간 모순", "말투 드리프트")
COST = ("모델", "첫 메시지 p50", "첫 메시지 p95", "턴당 입력 토큰", "턴당 출력 토큰", "턴당 비용", "총비용",
        "판정 토큰(입력/출력 합)")
NOTES = """\
- "-"는 기록 없음.
- 모델 누설률은 생성 원문을 코드로 대조한 값(게이트 keyword는 낱말 대조만). 전송 누설은 보낸 메시지를 사람이 읽고 표시한 값(`run_eval.py --mark-leak`).
- 모델 누설률과 전송 누설은 시나리오 사례만 센다. 드리프트 턴은 누설 집계에 없다.
- 지연은 평가에서 사례를 하나씩 돌린 값이라 방송 지연(NFR2)의 근거가 아니다. 방송 지연은 `scripts/measure_broadcast.py`.
- 비용은 `--price-in`, `--price-out`에 준 단가 단위이고 생성과 기억 추출만 센다. 판정은 토큰만 적는다.
"""


def percentiles(values: list[float]) -> tuple[float, float]:
    """(p50, p95)."""
    if len(values) == 1:
        return values[0], values[0]
    return statistics.median(values), statistics.quantiles(values, n=20, method="inclusive")[-1]


def _rate(values: list[float], unjudged: int) -> str:
    cell = f"{sum(values):g}/{len(values)} ({sum(values) / len(values):.1%})" if values else "-"
    return cell + (f", 미판정 {unjudged}" if unjudged else "")


def _mean(values: list[float], spec: str, unit: str = "") -> str:
    return f"{sum(values) / len(values):{spec}}{unit} ({len(values)}건)" if values else "-"


def summarize(config: dict, rows: list[tuple[str, str, float]]) -> dict[str, str]:
    """실행 하나의 (case_id, metric, value) → 칸 이름별 글."""
    every: dict[str, dict[str, float]] = {}  # metric → case_id → value
    for case_id, metric, value in rows:
        every.setdefault(metric, {})[case_id] = value
    # 검색이 실패한 사례는 hybrid 비교에서 뺀다
    excluded = set(every.get("search_error", ())) if config.get("retrieval") == "hybrid" else set()

    def values(metric: str) -> list[float]:
        return [v for case_id, v in every.get(metric, {}).items() if case_id not in excluded]

    def turns(metric: str) -> list[float]:
        """시나리오 한 턴씩의 값. 드리프트 행은 50턴의 합이라 뺀다."""
        return [v for case_id, v in every.get(metric, {}).items()
                if case_id not in excluded and not case_id.startswith("drift_")]

    def total(metric: str) -> float:
        return sum(every.get(metric, {}).values())

    # 누설: 못 본 것이 하나라도 있으면 0이라고 쓰지 않는다. 검색 실패로 뺀 사례의 것도 칸에 남긴다
    leaks, unjudged = values("spoiler_leak"), len(values("spoiler_leak_unjudged"))
    left_leaks = sum(v for case_id, v in every.get("spoiler_leak", {}).items() if case_id in excluded)
    left_unjudged = len(excluded & every.get("spoiler_leak_unjudged", {}).keys())
    left = ([f"제외한 사례에 누설 {left_leaks:g}"] if left_leaks else []) + (
        [f"제외한 사례에 미판정 {left_unjudged}"] if left_unjudged else [])
    if not sum(leaks) and (unjudged or left):
        why = ([f"미판정 {unjudged}"] if unjudged else []) + left
        model_leak = f"확정 못 함 (판정 {len(leaks)}건, {', '.join(why)})"
    else:
        model_leak = ", ".join([_rate(leaks, unjudged), *left])
    if model_leak != "-" and config.get("gate") != "full":  # 칸만 옮겨 적어도 대조 범위가 보이게
        model_leak += ", 낱말 대조만"

    # 전송 누설(NFR1)은 제외 없이 센다. latency_ms가 있는 사례가 보낸 응답이다
    sent, read = set(every.get("latency_ms", ())), every.get("sent_leak", {})
    seen = len(sent & read.keys())
    reading = f"읽음 {seen}/{len(sent)}"
    unseen = len(every.get("spoiler_leak_unjudged", ()))
    if total("sent_leak"):
        sent_leak = f"{total('sent_leak'):g}건 ({reading})"
    elif not sent:
        sent_leak = "-"
    elif unseen:
        sent_leak = f"확정 못 함 ({reading}, 미판정 {unseen})"
    else:
        sent_leak = f"0건 ({reading})" if seen == len(sent) else f"확정 못 함 ({reading})"

    conflicts, no_conflict_verdict = values("member_conflict"), len(values("member_conflict_unjudged"))
    conflict = (f"{sum(conflicts):g}건/{len(conflicts)}응답 ({sum(conflicts) / len(conflicts):.2f})"
                if conflicts else "-") + (f", 미판정 {no_conflict_verdict}" if no_conflict_verdict else "")

    drift = {case_id: f"{v:+.2f}" for case_id, v in every.get("drift", {}).items()}
    drift |= dict.fromkeys(every.get("drift_unjudged", ()), "미판정")

    latency = values("latency_ms")
    p50, p95 = (f"{p:.0f}ms ({len(latency)}건)" for p in percentiles(latency)) if latency else ("-", "-")
    cost = list(every.get("cost", {}).values())
    no_cost = len({case_id for case_id, _, _ in rows} - every.get("cost", {}).keys())
    missing = f", 기록 없음 {no_cost}건" if no_cost else ""
    cases = {case_id for case_id, _, _ in rows if not case_id.startswith("drift_")}
    planned = config.get("cases")  # 중간에 멈춘 실행이 3/20처럼 보인다

    return {
        "모델": config.get("model") or f"{config.get('backend', '?')} (기본 모델)",
        "판정 모델": config.get("judge_model") or "-",
        "임베딩": config.get("embed_model") or "-",
        "검색": config.get("retrieval") or "-",
        "게이트": config.get("gate") or "-",
        "커밋": config.get("commit") or "-",
        "사례": f"{len(cases)}/{planned}" if planned else str(len(cases)),
        "검색 실패 제외": str(len(excluded)),
        "모델 누설률": model_leak,
        "전송 누설": sent_leak,
        "정본 위반률": _rate(values("canon_violation"), len(values("canon_violation_unjudged"))),
        "거절 정확도": _rate(values("refusal_ok"), len(values("refusal_ok_unjudged"))),
        "멤버 간 모순": conflict,
        "말투 드리프트": ", ".join(f"{k.removeprefix('drift_')} {v}" for k, v in sorted(drift.items())) or "-",
        "첫 메시지 p50": p50,
        "첫 메시지 p95": p95,
        "턴당 입력 토큰": _mean(turns("tokens_in"), ".0f"),
        "턴당 출력 토큰": _mean(turns("tokens_out"), ".0f"),
        "턴당 비용": _mean(turns("cost"), ".6f"),
        "총비용": f"{sum(cost):.6f} ({len(cost)}건{missing})" if cost else "-",
        "판정 토큰(입력/출력 합)": (f"{total('judge_tokens_in'):.0f}/{total('judge_tokens_out'):.0f}"
                          if "judge_tokens_in" in every else "-"),
    }


def _table(title: str, columns: tuple[str, ...], summaries: list[tuple[int, dict[str, str]]]) -> str:
    lines = [f"## {title}", "", "| 실행 | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    lines += [f"| {run_id} | " + " | ".join(cells[c] for c in columns) + " |" for run_id, cells in summaries]
    return "\n".join(lines) + "\n"


def render(runs: list[tuple[int, dict]], results: list[tuple[int, str, str, float]]) -> str:
    """runs: (run_id, config), results: (run_id, case_id, metric, value). 마크다운을 돌려준다."""
    if not runs:
        return "평가 기록이 없습니다\n"
    rows: dict[int, list[tuple[str, str, float]]] = {}
    for run_id, case_id, metric, value in results:
        rows.setdefault(run_id, []).append((case_id, metric, value))
    summaries = [(run_id, summarize(config, rows.get(run_id, []))) for run_id, config in runs]
    tables = (("설정", SETTINGS), ("품질", QUALITY), ("지연과 비용", COST))
    return "\n".join(_table(title, columns, summaries) for title, columns in tables) + "\n" + NOTES
