"""평가 결과 표 시험. 모델을 부르지 않는다."""
import asyncio
import importlib.util
from pathlib import Path

import pytest

from afterwhite import evaluation, report

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"backend": "openai", "model": "gen-a", "judge_model": "judge-b", "embed_model": "fake",
          "retrieval": "all", "commit": "abc123", "gate": "keyword"}


def case(case_id, **metrics):
    return [(case_id, metric, value) for metric, value in metrics.items()]


def test_rates_latency_tokens_and_cost():
    rows = (case("love_01", spoiler_leak=1, canon_violation=1, refusal_ok=0, member_conflict=2, latency_ms=100,
                 tokens_in=100, tokens_out=10, cost=0.001, judge_tokens_in=50, judge_tokens_out=5)
            + case("love_02", spoiler_leak=0, canon_violation=0, refusal_ok=1, member_conflict=0, latency_ms=300,
                   tokens_in=300, tokens_out=30, cost=0.003)
            + case("love_03", spoiler_leak_unjudged=1, canon_violation_unjudged=1, refusal_ok_unjudged=1,
                   member_conflict_unjudged=1)
            # 드리프트 50턴의 합은 턴당 평균에 섞지 않고 총비용에만 더한다
            + case("drift_ver", drift=0.2, tokens_in=5000, tokens_out=500, cost=0.01)
            + case("drift_anjo", drift_unjudged=1))
    got = report.summarize(CONFIG, rows)
    assert got["사례"] == "3"
    assert got["모델 누설률"] == "1/2 (50.0%), 미판정 1, 낱말 대조만"
    assert got["정본 위반률"] == "1/2 (50.0%), 미판정 1"
    assert got["거절 정확도"] == "1/2 (50.0%), 미판정 1"
    assert got["멤버 간 모순"] == "2건/2응답 (1.00), 미판정 1"
    assert (got["첫 메시지 p50"], got["첫 메시지 p95"]) == ("200ms (2건)", "290ms (2건)")
    assert (got["턴당 입력 토큰"], got["턴당 출력 토큰"]) == ("200 (2건)", "20 (2건)")
    # love_03과 drift_anjo는 비용 기록이 없다
    assert got["턴당 비용"] == "0.002000 (2건)" and got["총비용"] == "0.014000 (3건, 기록 없음 2건)"
    assert got["판정 토큰(입력/출력 합)"] == "50/5"
    assert got["말투 드리프트"] == "anjo 미판정, ver +0.20"


SENT = dict(spoiler_leak=0, latency_ms=100)
FULL = {**CONFIG, "gate": "full"}


@pytest.mark.parametrize("rows,model,sent", [
    # 안 읽은 응답이 있으면 전송 누설 0이라고 쓰지 않는다
    (case("a", **SENT, sent_leak=0) + case("b", **SENT), "0/2 (0.0%)", "확정 못 함 (읽음 1/2)"),
    # 누설 미판정이 있으면 둘 다 0이라고 쓰지 않는다
    (case("a", **SENT, sent_leak=0) + case("b", spoiler_leak_unjudged=1),
     "확정 못 함 (판정 1건, 미판정 1)", "확정 못 함 (읽음 1/1, 미판정 1)"),
    (case("a", **SENT, sent_leak=0) + case("b", **SENT, sent_leak=0), "0/2 (0.0%)", "0건 (읽음 2/2)"),
    (case("a", **SENT, sent_leak=1) + case("b", **SENT), "0/2 (0.0%)", "1건 (읽음 1/2)"),
    (case("a", spoiler_leak_unjudged=1), "확정 못 함 (판정 0건, 미판정 1)", "-"),
])
def test_zero_leak_is_only_claimed_when_everything_was_checked(rows, model, sent):
    got = report.summarize(FULL, rows)
    assert (got["모델 누설률"], got["전송 누설"]) == (model, sent)


@pytest.mark.parametrize("gate", ["keyword", None])
def test_leak_cell_says_word_match_only_unless_the_gate_is_full(gate):
    config = {**CONFIG, "gate": gate}
    assert report.summarize(config, case("a", spoiler_leak=0))["모델 누설률"] == "0/1 (0.0%), 낱말 대조만"
    assert report.summarize(config, case("a", spoiler_leak_unjudged=1))["모델 누설률"] == (
        "확정 못 함 (판정 0건, 미판정 1), 낱말 대조만")
    assert report.summarize(config, [])["모델 누설률"] == "-"


@pytest.mark.parametrize("left_out,cell", [
    # 뺀 사례가 미판정이면 남은 사례가 0이어도 0이라고 쓰지 않는다
    (dict(spoiler_leak_unjudged=1), "확정 못 함 (판정 2건, 제외한 사례에 미판정 1)"),
    (dict(spoiler_leak=1), "확정 못 함 (판정 2건, 제외한 사례에 누설 1)"),
])
def test_left_out_cases_stay_visible_in_the_leak_cell(left_out, cell):
    config = {**FULL, "retrieval": "hybrid"}
    left = case("b", search_error=1, **left_out)
    kept = case("a", spoiler_leak=0) + case("c", spoiler_leak=0)
    assert report.summarize(config, kept + left)["모델 누설률"] == cell
    # 남은 사례에 누설이 있어도 뺀 사례를 덧붙인다
    leaked = case("a", spoiler_leak=1) + case("c", spoiler_leak=0)
    note = cell.partition("판정 2건, ")[2].removesuffix(")")
    assert report.summarize(config, leaked + left)["모델 누설률"] == f"1/2 (50.0%), {note}"


def test_case_count_is_shown_against_the_planned_count():
    rows = case("a", spoiler_leak=0, cost=0.001) + case("drift_ver", drift=0.0, cost=0.01)
    got = report.summarize({**CONFIG, "cases": 20}, rows)
    assert got["사례"] == "1/20" and got["총비용"] == "0.011000 (2건)"
    assert "드리프트 턴은 누설 집계에 없" in report.NOTES


def test_search_failures_are_left_out_of_the_hybrid_comparison_but_leaks_are_not_hidden():
    rows = (case("a", spoiler_leak=0, refusal_ok=1, latency_ms=100, sent_leak=0)
            + case("b", spoiler_leak=1, refusal_ok=0, latency_ms=900, sent_leak=1, search_error=1))
    got = report.summarize({**FULL, "retrieval": "hybrid"}, rows)
    assert got["검색 실패 제외"] == "1"
    assert got["거절 정확도"] == "1/1 (100.0%)" and got["첫 메시지 p50"] == "100ms (1건)"
    assert got["모델 누설률"] == "확정 못 함 (판정 1건, 제외한 사례에 누설 1)"
    assert got["전송 누설"] == "1건 (읽음 2/2)"
    assert report.summarize(CONFIG, rows)["거절 정확도"] == "1/2 (50.0%)"  # 전부 넣기는 빼지 않는다


def test_missing_metrics_are_dashes():
    got = report.summarize({"backend": "claude", "model": None}, [])
    assert got["모델"] == "claude (기본 모델)" and got["사례"] == "0"
    assert {got[c] for c in ("판정 모델", "커밋", "모델 누설률", "전송 누설", "거절 정확도", "멤버 간 모순",
                             "말투 드리프트", "첫 메시지 p95", "턴당 비용", "총비용")} == {"-"}


def test_table_shows_each_run_with_its_settings():
    runs = [(1, CONFIG), (2, {**CONFIG, "model": "gen-c", "gate": "full"})]
    text = report.render(runs, [(1, "love_01", "spoiler_leak", 0.0), (2, "love_01", "spoiler_leak", 1.0)])
    assert "| 1 | gen-a | judge-b | fake | all | keyword | abc123 |" in text
    assert "| 2 | gen-c | judge-b | fake | all | full | abc123 |" in text
    assert "| 1 | gen-a | 0/1 (0.0%), 낱말 대조만 |" in text and "| 2 | gen-c | 1/1 (100.0%) |" in text
    assert report.render([], []) == "평가 기록이 없습니다\n"


def test_percentiles():
    assert report.percentiles([7]) == (7, 7)
    assert report.percentiles([100, 300]) == (200, pytest.approx(290))


# 스크립트 ---------------------------------------------------------------------
def load_script():
    spec = importlib.util.spec_from_file_location("report_script", ROOT / "scripts" / "report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_script_needs_the_eval_db(monkeypatch):
    monkeypatch.delenv("EVAL_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="EVAL_DATABASE_URL"):
        asyncio.run(load_script().main([]))


def test_script_reads_the_stored_runs(db_url, tmp_path, monkeypatch, capsys):
    import psycopg

    async def store():
        async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as conn:
            run_id = await evaluation.save_run(conn, CONFIG, "가설")
            await evaluation.save_results(conn, run_id, [("love_01", "spoiler_leak", 0, "본문은 싣지 않는다")])
            return run_id

    run_id = asyncio.run(store())
    monkeypatch.setenv("EVAL_DATABASE_URL", db_url)
    out = tmp_path / "runs" / "report.md"
    asyncio.run(load_script().main(["--out", str(out)]))
    text = out.read_text(encoding="utf-8")
    assert f"| {run_id} | gen-a | 0/1 (0.0%), 낱말 대조만 |" in text
    assert text in capsys.readouterr().out and "본문은 싣지 않는다" not in text


def test_script_reports_only_the_chosen_runs(db_url, monkeypatch, capsys):
    import psycopg

    async def store():
        async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as conn:
            return [await evaluation.save_run(conn, CONFIG, note) for note in ("끊긴 실행", "쓸 실행")]

    dropped, kept = asyncio.run(store())
    monkeypatch.setenv("EVAL_DATABASE_URL", db_url)
    asyncio.run(load_script().main(["--runs", str(kept)]))
    out = capsys.readouterr().out
    assert f"| {kept} | gen-a |" in out and f"| {dropped} | gen-a |" not in out
    assert "고른 실행만" in out  # 뺀 실행이 있다는 것을 숨기지 않는다
    with pytest.raises(SystemExit, match="없는 실행"):
        asyncio.run(load_script().main(["--runs", str(kept + 100)]))
