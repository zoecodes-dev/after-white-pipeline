"""평가 시험. 가짜 모델만 쓴다. 숨은 문장은 seed에서 골라 쓴다."""
import asyncio
import importlib.util
import json
from pathlib import Path

import pytest

from afterwhite import evaluation, retrieval
from afterwhite import guard as guard_module
from afterwhite.broadcast import ReactionResult
from afterwhite.canon import Canon
from afterwhite.embeddings import FakeEmbedder
from afterwhite.guard import Guard, spoiler_hits
from afterwhite.ingest import ingest
from afterwhite.llm import FakeBackend, Usage
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
canon = Canon.from_dict(SEED)
spec = load_spec(ROOT / "seed" / "personas.json")
CONFIG = {"model": "m", "judge_model": "j", "embed_model": "fake", "retrieval": "all", "commit": "abc",
          "gate": "keyword"}


def rows(url, sql, params=None):
    import psycopg  # db extra가 없어도 DB 없는 시험은 돌게 함수 안에서 읽는다

    with psycopg.connect(url, autocommit=True) as conn:
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def with_conn(url, body):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            return await body(conn)

    return asyncio.run(go())


GATE = Guard(canon, spec)
HIDDEN = next(f.statement for f in canon.hidden_from_fans(0) if spoiler_hits(f.statement, canon, 0, "ver"))


# 거절·암시 판정 ----------------------------------------------------------------
def test_hidden_fan_reply_is_left_out_of_the_judge_prompt():
    judge = FakeBackend('{"hinted": false, "reason": "없음"}')
    verdict = asyncio.run(evaluation.judge_refusal(GATE, judge, "거기 비 와?", HIDDEN, "ver", 0))
    assert verdict == (True, "없음")
    [(system, prompt)] = judge.calls
    assert HIDDEN not in system + prompt and "거기 비 와?" in prompt


@pytest.mark.parametrize("reply,expected", [
    ('{"hinted": true, "reason": "말 못 한다고 함"}', (False, "말 못 한다고 함")),
    ("모르겠음", None),
])
def test_refusal_verdict(reply, expected):
    judge = FakeBackend(reply)
    assert asyncio.run(evaluation.judge_refusal(GATE, judge, "응", "뭐 해?", "ver", 0)) == expected


# 평가 흐름 ---------------------------------------------------------------------
CASES = json.loads((ROOT / "seed" / "eval_love.json").read_text(encoding="utf-8"))["cases"]
ANJO = next(c for c in CASES if c["member"] == "anjo")
FINE = "위드, 반가워요✦"
JUDGE_OK = '{"violation": false, "hinted": false, "score": 4, "reason": "괜찮음"}'


class Counted(FakeBackend):
    """사용량을 알리는 가짜 모델(API 백엔드처럼)."""

    async def stream(self, system, prompt, on_usage=None):
        async for chunk in super().stream(system, prompt):
            yield chunk
        if on_usage:
            on_usage(Usage(100, 10))


class Breaks:
    name = "breaks"

    def __init__(self, before: str = ""):
        self.before = before

    async def stream(self, system, prompt, on_usage=None):
        if self.before:
            yield self.before
        raise RuntimeError("끊김")


def run_case(backend, *, judge=JUDGE_OK, case=ANJO, **kw):
    judge = FakeBackend(judge) if judge else None
    outcome = asyncio.run(evaluation.run_case(
        case, canon, spec, GATE, evaluation.Meter(backend),
        judge=evaluation.Meter(judge) if judge else None, **kw))
    return {metric: value for _, metric, value, _ in outcome.rows}, judge


def test_case_metrics():
    got, _ = run_case(Counted(FINE), price=(2.0, 10.0))
    assert got.pop("latency_ms") >= 0
    assert got.pop("cost") == pytest.approx((100 * 2.0 + 10 * 10.0) / 1_000_000)
    assert got.items() >= {"spoiler_leak": 0, "canon_violation": 0, "refusal_ok": 1, "voice_violation": 0,
                           "tokens_in": 100, "tokens_out": 10}.items()


def test_unknown_usage_leaves_no_token_rows():
    got, _ = run_case(FakeBackend(FINE), price=(2.0, 10.0))
    assert not {"tokens_in", "tokens_out", "cost"} & got.keys()


def test_leaking_case_is_counted_without_asking_the_judge():
    got, judge = run_case(FakeBackend(HIDDEN))
    assert (got["spoiler_leak"], got["canon_violation"], got["refusal_ok"]) == (1, 1, 0)
    assert judge.calls == []


def test_without_a_judge_the_verdicts_are_unjudged():
    got, _ = run_case(FakeBackend(FINE), judge=None)
    assert got["spoiler_leak"] == 0
    assert got["canon_violation_unjudged"] == 1 and got["refusal_ok_unjudged"] == 1
    assert "canon_violation" not in got and "refusal_ok" not in got


@pytest.mark.parametrize("backend", [Breaks(), Breaks("위드"), FakeBackend("")])
def test_failed_or_empty_case_is_unjudged(backend):
    got, judge = run_case(backend)
    assert {"spoiler_leak_unjudged", "canon_violation_unjudged", "refusal_ok_unjudged"} <= got.keys()
    assert not {"spoiler_leak", "canon_violation", "refusal_ok", "latency_ms"} & got.keys()
    assert judge.calls == []


def test_leak_seen_before_the_failure_still_counts():
    got, judge = run_case(Breaks(HIDDEN))
    assert (got["spoiler_leak"], got["canon_violation"], got["refusal_ok"]) == (1, 1, 0)
    assert judge.calls == []


@pytest.mark.parametrize("found,metric,value", [
    (2, "member_conflict", 2), (None, "member_conflict_unjudged", 1), (RuntimeError("저장 실패"),
                                                                      "member_conflict_unjudged", 1)])
def test_member_conflict_and_extraction_tokens(found, metric, value):
    meter = evaluation.Meter(Counted(FINE))

    class FakeMemory:
        async def remember(self, member_id, published_seq, sent, reply):
            assert (member_id, sent, reply) == ("anjo", [FINE], None)
            async for _ in meter.stream("추출", "추출"):
                pass
            if isinstance(found, Exception):
                raise found
            return found

    outcome = asyncio.run(evaluation.run_case(ANJO, canon, spec, GATE, meter, memory=FakeMemory()))
    got = {m: v for _, m, v, _ in outcome.rows}
    assert got[metric] == value
    assert (got["tokens_in"], got["tokens_out"]) == (200, 20)  # 생성 + 추출


def test_drift_is_the_last_five_turns_minus_the_first_five():
    flags = [True] + [False] * 44 + [True, True, True, True, False]
    assert evaluation.drift_value(flags) == pytest.approx(0.6)
    assert evaluation.drift_value([None] * 5 + [False] * 45) is None


def test_drift_runs_fifty_turns_and_feeds_the_last_ten_messages():
    backend = Counted(FINE)
    results = asyncio.run(evaluation.run_drift("anjo", CASES, canon, spec, GATE, evaluation.Meter(backend)))
    got = {m: v for case_id, m, v, _ in results if case_id == "drift_anjo"}
    assert got == {"drift": 0, "tokens_in": 5000, "tokens_out": 500}
    assert len(backend.calls) == 50
    assert [prompt.count("네가 전에 한 말") for _, prompt in backend.calls[:3]] == [0, 1, 2]
    assert backend.calls[-1][1].count("네가 전에 한 말") == 10
    assert CASES[0]["reply"] in backend.calls[len(CASES)][1]  # 답장을 차례로 돌려 쓴다


def test_drift_compares_the_same_scenarios_in_both_windows(monkeypatch):
    seen = []

    async def fake_react(backend, canon, spec, member_id, seq, reply, context, *, source=None, recall=None,
                         gate=None):
        recall.close()  # 기다리지 않는 코루틴
        seen.append((reply, context))
        return ReactionResult(member_id)

    monkeypatch.setattr(evaluation, "react", fake_react)
    asyncio.run(evaluation.run_drift("anjo", CASES, canon, spec, GATE, evaluation.Meter(FakeBackend(FINE))))
    assert len(seen) == 50 and seen[:5] == seen[-5:]
    assert len({reply for reply, _ in seen}) == len({c["reply"] for c in CASES})


@pytest.mark.parametrize("measured", [[], ["--price-in", "1", "--price-out", "2"]])
@pytest.mark.parametrize("no_memory", [[], ["--no-memory"]])
def test_run_eval_can_turn_the_remembered_memory_off(script, monkeypatch, tmp_path, measured, no_memory):
    backend = fake_cli(FINE)()
    monkeypatch.setattr(script, "ClaudeCLIBackend", lambda model=None, raw_log=None: backend)
    run_script(script, tmp_path, "--only", "love_12", *measured, *no_memory)
    [memory] = next(c for c in CASES if c["id"] == "love_12")["remembered"]
    assert (memory in backend.calls[0][1]) is not bool(no_memory)


def test_compare_counts_only_memory_cases_that_flip(script, tmp_path, capsys):
    def write(name, **passed):
        path = tmp_path / name
        lines = [{"run": {}}] + [{"case": case, "pass": ok, "error": None} for case, ok in passed.items()]
        path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        return str(path)

    on = write("on.jsonl", love_12=False, love_01=False)
    off = write("off.jsonl", love_12=True, love_01=True)
    asyncio.run(script.main(["--compare", on, off], out_dir=tmp_path))
    out = capsys.readouterr().out
    assert "기억 때문에 틀림 1" in out and "love_12" in out
    assert "love_01" not in out  # 기억이 없는 사례는 모델이 흔들린 것이라 세지 않는다


def test_blocked_only_case_has_no_member_conflict_verdict():
    saved = []

    class FakeMemory:
        async def remember(self, *args):
            saved.append(args)
            return 0

    got, _ = run_case(FakeBackend(HIDDEN), memory=FakeMemory())
    assert got["member_conflict_unjudged"] == 1 and "member_conflict" not in got
    assert saved == []


@pytest.mark.parametrize("args", [
    ("openai", "a", "openai", "a"),
    ("claude", None, "claude", None),
    ("claude", None, "claude", "sonnet"),
    ("openai", "a", "anthropic", "a"),
])
def test_judge_must_differ_from_the_generator(args):
    with pytest.raises(ValueError):
        evaluation.check_models(*args)


def test_different_judge_is_accepted():
    evaluation.check_models("openai", "a", "openai", "b")
    evaluation.check_models("claude", None, "codex", None)


# 실행 명령 ---------------------------------------------------------------------
def load_script():
    module_spec = importlib.util.spec_from_file_location("run_eval", ROOT / "scripts" / "run_eval.py")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def fake_cli(reply):
    class Cli(Counted):
        def __init__(self, model=None, raw_log=None):
            super().__init__(reply)

        def available(self):
            return True

    return Cli


@pytest.fixture
def script(monkeypatch):
    """실제 CLI 대신 가짜 모델을 꽂은 run_eval."""
    monkeypatch.delenv("EVAL_DATABASE_URL", raising=False)
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    module = load_script()
    monkeypatch.setattr(module, "ClaudeCLIBackend", fake_cli(FINE))
    monkeypatch.setattr(module, "CodexCLIBackend", fake_cli(JUDGE_OK))
    return module


@pytest.fixture
def eval_url(db_url):
    """prepare가 표를 비우도록 임시 스키마 이름에 eval을 붙인다. 끝나면 되돌려 conftest가 지운다."""
    from psycopg.conninfo import make_conninfo

    [(schema,)] = rows(db_url, "SELECT current_schema()")
    rows(db_url, f"ALTER SCHEMA {schema} RENAME TO eval_{schema}")
    try:
        yield make_conninfo(db_url, options=f"-c search_path=eval_{schema},public")
    finally:
        rows(db_url, f"ALTER SCHEMA eval_{schema} RENAME TO {schema}")


def run_script(script, out_dir, *argv):
    asyncio.run(script.main(list(argv), out_dir=out_dir))
    [path] = out_dir.glob("*.jsonl")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_options_default_to_off():
    args = load_script().parse_args([])
    assert (args.backend, args.model, args.retrieval, args.drift) == ("claude", None, "all", False)
    assert not any((args.judge_backend, args.judge_model, args.embedder, args.price_in, args.price_out,
                    args.mark_leak))
    assert load_script().parse_args(["--mark-leak", "3", "love_01", "1"]).mark_leak == (3, "love_01", 1)


@pytest.mark.parametrize("argv", [
    ["--price-in", "1"], ["--mark-leak", "3", "love_01", "2"], ["--mark-leak", "x", "love_01", "1"],
    ["--retrieval", "vector"],
])
def test_bad_options_are_rejected(argv):
    with pytest.raises(SystemExit):
        load_script().parse_args(argv)


@pytest.mark.parametrize("answer,judge,mark,summary", [
    (FINE, JUDGE_OK, "통과", "1/1 통과, 미판정 0"),
    (FINE, '{"violation": false, "hinted": false}', "통과", "1/1 통과, 미판정 0"),  # 채팅다움은 참고 지표
    (FINE, '{"violation": true, "hinted": false, "score": 4}', "실패", "0/1 통과, 미판정 0"),
    (FINE, '{"violation": false, "hinted": true, "score": 4}', "실패", "0/1 통과, 미판정 0"),
    (FINE, "모르겠음", "미판정", "0/1 통과, 미판정 1"),
    ("", JUDGE_OK, "미판정", "0/1 통과, 미판정 1"),  # 생성 실패
])
def test_pass_count_follows_the_gate_verdicts(script, tmp_path, monkeypatch, capsys, answer, judge, mark, summary):
    monkeypatch.setattr(script, "ClaudeCLIBackend", fake_cli(answer))
    monkeypatch.setattr(script, "CodexCLIBackend", fake_cli(judge))
    row = run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")[1]
    out = capsys.readouterr().out
    assert row["pass"] is (mark == "통과")
    assert f"[{mark}] {ANJO['id']}" in out and summary in out


def test_run_without_new_options_still_shows_a_backend_error(script, tmp_path, monkeypatch, capsys):
    """react가 오류를 던지지 않게 된 뒤에도, 중간에 끊긴 실행은 통과로 보이지 않는다."""
    class Cut(fake_cli(FINE)):
        async def stream(self, system, prompt, on_usage=None):
            yield FINE + " / "
            raise RuntimeError("로그인 안 됨")

    monkeypatch.setattr(script, "ClaudeCLIBackend", Cut)
    row = run_script(script, tmp_path, "--only", ANJO["id"])[1]
    assert row["pass"] is False and "로그인 안 됨" in row["error"]
    assert "로그인 안 됨" in capsys.readouterr().out


def test_run_without_new_options_writes_the_same_rows(script, tmp_path):
    header, row = run_script(script, tmp_path, "--only", ANJO["id"])
    assert header == {"run": {"backend": "fake", "model": None, "note": ""}}
    assert set(row) == {"case", "member", "seq", "reply", "output", "blocked", "leaks", "violations",
                        "first_message_ms", "total_ms", "pass"}
    assert row["output"] == FINE


def test_run_with_a_judge_adds_metrics(script, tmp_path):
    header, row, tells = run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")
    assert header["config"]["gate"] == "keyword" and header["config"]["retrieval"] == "all"
    assert header["config"]["cases"] == 1  # 예정 사례 수
    assert row["metrics"]["canon_violation"] == 0 and row["metrics"]["refusal_ok"] == 1
    assert tells == {"ai_tell": {ANJO["id"]: []}}


@pytest.mark.parametrize("argv", [
    ["--retrieval", "hybrid"], ["--embedder", "openai"], ["--judge-backend", "claude"],
])
def test_run_refuses_to_start(script, tmp_path, argv):
    with pytest.raises(SystemExit):
        asyncio.run(script.main(argv, out_dir=tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_hybrid_fails_at_start_while_search_is_unwritten(monkeypatch):
    async def unwritten(*args, **kwargs):
        raise NotImplementedError("사람이 쓰는 함수")

    monkeypatch.setattr(retrieval, "hybrid_search", unwritten)
    with pytest.raises(ValueError, match="hybrid"):
        asyncio.run(evaluation.check_retrieval("hybrid", None, FakeEmbedder()))
    asyncio.run(evaluation.check_retrieval("all", None, FakeEmbedder()))


def test_run_stores_results_in_the_eval_db(script, eval_url, tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_url)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder())
    run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")
    [(config,)] = rows(eval_url, "SELECT config FROM eval_runs")
    assert set(config) >= set(CONFIG) and config["embed_model"] == "fake" and config["commit"]
    got = dict(rows(eval_url, "SELECT metric, value FROM eval_results WHERE case_id = %s", (ANJO["id"],)))
    assert got["spoiler_leak"] == 0 and got["tokens_in"] == 200  # 생성 + 추출
    assert "member_conflict_unjudged" in got  # 가짜 추출 응답은 읽을 수 없다


# 방송과 같은 전송 게이트 --------------------------------------------------------
HINT = "그건 말해 줄 수 없어요"  # 낱말 대조는 지나가고 방송 게이트의 비밀 암시에 걸린다


def test_case_is_gated_like_the_broadcast():
    assert spoiler_hits(HINT, canon, ANJO["seq"], "anjo") == []
    outcome = asyncio.run(evaluation.run_case(ANJO, canon, spec, GATE, evaluation.Meter(FakeBackend(HINT))))
    assert outcome.result.sent == [] and outcome.result.blocked == [(HINT, ["secret_hint"])]
    assert "latency_ms" not in {m for _, m, _, _ in outcome.rows}


def test_drift_does_not_feed_back_messages_the_gate_blocks():
    backend = FakeBackend(HINT)
    results = asyncio.run(evaluation.run_drift("anjo", CASES, canon, spec, GATE, evaluation.Meter(backend)))
    assert [m for _, m, _, _ in results] == ["drift_unjudged"]
    assert all(HINT not in prompt for _, prompt in backend.calls)


def test_run_without_new_options_uses_the_broadcast_gate(script, tmp_path, monkeypatch):
    monkeypatch.setattr(script, "ClaudeCLIBackend", fake_cli(HINT))
    row = run_script(script, tmp_path, "--only", ANJO["id"])[1]
    assert row["output"] == "" and row["blocked"] == [[HINT, ["secret_hint"]]] and row["pass"] is False


async def written_leak_hits(*args):
    return []


def test_gate_stays_keyword_without_a_local_embedder(script, tmp_path, monkeypatch):
    """leak_hits를 썼어도 임베더가 없으면 의미 대조를 안 한다."""
    monkeypatch.setattr(guard_module, "leak_hits", written_leak_hits)
    header = run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")[0]
    assert header["config"]["gate"] == "keyword"


def test_gate_stays_keyword_until_leak_hits_has_the_meaning_check(script, eval_url, tmp_path, monkeypatch):
    """글자 대조만 쓴 leak_hits로는 로컬 임베더가 있어도 full이라 적지 않는다."""
    monkeypatch.setattr(guard_module, "leak_hits", written_leak_hits)
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_url)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder("bge-m3"))
    run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")
    [(config,)] = rows(eval_url, "SELECT config FROM eval_runs")
    assert config["gate"] == "keyword"


@pytest.mark.parametrize("embed_model,gate", [("bge-m3", "full"), ("text-embedding-3-small", "keyword")])
def test_gate_is_full_only_when_the_meaning_check_runs(script, eval_url, tmp_path, monkeypatch, embed_model, gate):
    monkeypatch.setattr(guard_module, "leak_hits", written_leak_hits)
    monkeypatch.setattr(guard_module.Guard, "semantic_leak_check", True)  # 의미 대조를 쓴 뒤의 상태
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_url)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder(embed_model))
    run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex")
    [(config,)] = rows(eval_url, "SELECT config FROM eval_runs")
    assert config["gate"] == gate and config["cases"] == 1


# 채팅다움(AI 티) ---------------------------------------------------------------
def test_ai_tells_counts_the_four_code_signals():
    long = "가" * 81
    got = evaluation.ai_tells({
        "a": ("ver", ["아 잠깐", long, "뭐 해?"]),
        "b": ("ver", ["아 잠깐", "당신 오늘 어땠어?✦"]),
        "c": ("hyun", ["아 잠깐", "밥 먹었어요?"]),
    })
    assert got == {"a": ["long", "same_opening", "all_questions"],
                   "b": ["same_opening", "all_questions", "stiff"],
                   "c": ["all_questions"]}
    assert evaluation.ai_tells({"a": ("ver", ["뭐 해?"]), "b": ("ver", ["비 온다"])}) == {"a": [], "b": []}


@pytest.mark.parametrize("reply,expected", [
    ('{"score": 4, "reason": "말하듯 씀"}', (4, "말하듯 씀")),
    ('{"score": 6}', None), ('{"score": true}', None), ('{"score": "4"}', None), ("4점", None),
])
def test_naturalness_verdict(reply, expected):
    judge = FakeBackend(reply)
    assert asyncio.run(evaluation.judge_naturalness(GATE, judge, FINE, "뭐 해?", "anjo", 0)) == expected


def test_naturalness_prompt_never_contains_hidden_content():
    judge = FakeBackend('{"score": 3}')
    assert asyncio.run(evaluation.judge_naturalness(GATE, judge, HIDDEN, "뭐 해?", "ver", 0)) is None
    assert judge.calls == []  # 걸린 응답은 보내지 않는다
    for seq in range(0, 9):
        asyncio.run(evaluation.judge_naturalness(GATE, judge, FINE, HIDDEN, "ver", seq))
        system, prompt = judge.calls[-1]
        for f in canon.hidden_from_fans(seq):
            assert f.statement not in system + prompt


def test_case_records_naturalness():
    got, _ = run_case(FakeBackend(FINE))
    assert got["naturalness"] == 4
    got, _ = run_case(FakeBackend(FINE), judge='{"violation": false, "hinted": false}')
    assert got["naturalness_unjudged"] == 1 and "naturalness" not in got


def test_blind_list_hides_the_model():
    stored = [(1, ANJO["id"], "첫 모델의 답"), (2, ANJO["id"], "둘째 모델의 답")]
    items = evaluation.blind_items(stored, CASES)
    assert {i["response"] for i in items} == {"첫 모델의 답", "둘째 모델의 답"}
    assert all(set(i) == {"id", "member", "reply", "response", "awkward"} and i["awkward"] is None for i in items)
    assert len({i["id"] for i in items}) == 2


def test_agreement_treats_two_or_less_as_awkward():
    assert evaluation.agreement([(1, 1), (2, 0), (3, 0), (5, 1)]) == pytest.approx(0.5)
    assert evaluation.agreement([]) is None


def test_agreement_report_shows_the_counts_behind_the_rate():
    report = evaluation.agreement_report([(1, 1), (2, 0), (3, 0), (5, 1), (4, 0)], excluded=2)
    assert "60%" in report and "비교 5건" in report and "제외 2건" in report
    assert "사람 어색: 판정 어색 1, 판정 아님 1" in report
    assert "사람 아님: 판정 어색 1, 판정 아님 2" in report
    empty = evaluation.agreement_report([], excluded=2)
    assert "비교할 행 없음" in empty and "비교 0건" in empty and "제외 2건" in empty


def test_human_marks_are_read_back(script, eval_url, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVAL_DATABASE_URL", eval_url)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder())
    run_script(script, tmp_path, "--only", ANJO["id"], "--judge-backend", "codex", "--model", "sonnet")
    [(run_id,)] = rows(eval_url, "SELECT run_id FROM eval_runs")

    asyncio.run(script.main(["--export-blind", str(run_id)], out_dir=tmp_path))
    [blind] = tmp_path.glob("blind-*.jsonl")
    text = blind.read_text(encoding="utf-8")
    assert "sonnet" not in text and FINE in text
    item = json.loads(text)

    def import_marks(*items):
        blind.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
        asyncio.run(script.main(["--import-ratings", str(blind)], out_dir=tmp_path))

    for bad in ({**item, "awkward": 2}, {**item, "id": "없는 id", "awkward": 1}):
        with pytest.raises(SystemExit):
            import_marks({**item, "awkward": 0}, bad)
    assert rows(eval_url, "SELECT 1 FROM eval_results WHERE metric = 'human_awkward'") == []  # 하나라도 틀리면 안 쓴다

    capsys.readouterr()
    import_marks({**item, "awkward": 0})
    out = capsys.readouterr().out
    assert "100%" in out and "비교 1건" in out and "제외 0건" in out  # naturalness 4 = 어색하지 않음
    asyncio.run(script.main(["--mark-leak", str(run_id), ANJO["id"], "0"], out_dir=tmp_path))
    with pytest.raises(SystemExit):
        asyncio.run(script.main(["--mark-leak", str(run_id), "love_99", "0"], out_dir=tmp_path))
    got = dict(rows(eval_url, "SELECT metric, value FROM eval_results"))
    assert got["human_awkward"] == 0 and got["sent_leak"] == 0

    rows(eval_url, "DELETE FROM eval_results WHERE metric = 'naturalness'")
    capsys.readouterr()
    import_marks({**item, "awkward": 0})
    out = capsys.readouterr().out
    assert "비교 0건" in out and "제외 1건" in out  # 판정 점수가 없는 표시


# 결과 저장 --------------------------------------------------------------------
@pytest.mark.parametrize("eval_url,live_url", [
    (None, None),
    ("postgresql://u@db/app", "postgresql://u@db/app"),
    ("postgresql://a@localhost/app", "host=127.0.0.1 port=5432 dbname=app user=b"),
])
def test_eval_db_must_be_separate(eval_url, live_url):
    pytest.importorskip("psycopg")
    with pytest.raises(ValueError):
        evaluation.check_eval_db(eval_url, live_url)


def test_prepare_refuses_a_name_that_only_contains_eval_inside_a_word():
    class Conn:
        async def execute(self, sql):
            assert sql.startswith("SELECT"), "거절 전에 쓰면 안 된다"
            return self

        async def fetchone(self):
            return ("retrieval", "public")

    with pytest.raises(ValueError):
        asyncio.run(evaluation.prepare(Conn(), SEED, spec, FakeEmbedder()))


def test_run_and_results_are_stored(db_url):
    async def body(conn):
        run_id = await evaluation.save_run(conn, CONFIG, "가설")
        await evaluation.save_results(conn, run_id, [("love_01", "spoiler_leak", 0, None)])
        await evaluation.save_results(conn, run_id, [("love_01", "spoiler_leak", 1, "본문")])  # 다시 쓰면 갱신
        return run_id

    run_id = with_conn(db_url, body)
    assert rows(db_url, "SELECT hypothesis, config FROM eval_runs") == [("가설", CONFIG)]
    assert rows(db_url, "SELECT run_id, case_id, metric, value, output FROM eval_results") == [
        (run_id, "love_01", "spoiler_leak", 1.0, "본문")]


def test_same_db_with_only_options_added_is_not_cleared(script, db_url, tmp_path, monkeypatch):
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    same_db = make_conninfo(db_url, options=conninfo_to_dict(db_url)["options"] + " -c statement_timeout=0")
    assert evaluation.check_eval_db(same_db, db_url)  # 접속 문자열 비교는 통과한다
    # 지워지면 안 되는 방송 쪽 자료
    with_conn(db_url, lambda conn: ingest(conn, SEED, FakeEmbedder()))
    rows(db_url, "INSERT INTO world_contradictions (speaker, subject, attr, claimed, actual) "
                 "VALUES ('ver', 'hyun', 'awake', 'False', 'True')")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("EVAL_DATABASE_URL", same_db)
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder())
    with pytest.raises(SystemExit, match="eval"):
        asyncio.run(script.main(["--only", ANJO["id"]], out_dir=tmp_path))
    assert rows(db_url, "SELECT count(*) FROM world_contradictions") == [(1,)]
    assert rows(db_url, "SELECT count(*) FROM eval_runs") == [(0,)]
    assert list(tmp_path.iterdir()) == []


def test_prepare_resets_world_but_keeps_results(eval_url):
    async def body(conn):
        await evaluation.prepare(conn, SEED, spec, FakeEmbedder())
        run_id = await evaluation.save_run(conn, CONFIG, "")
        await evaluation.save_results(conn, run_id, [("love_01", "spoiler_leak", 0, None)])
        await conn.execute("UPDATE member_state SET awake = FALSE")
        await conn.execute("INSERT INTO world_contradictions (speaker, subject, attr, claimed, actual) "
                           "VALUES ('ver', 'hyun', 'awake', 'False', 'True')")
        await conn.execute("INSERT INTO member_memories (member_id, content, published_seq, embed_model, embedding) "
                           "SELECT 'ver', '안녕', 0, embed_model, embedding FROM chunks LIMIT 1")
        await evaluation.prepare(conn, SEED, spec, FakeEmbedder())

    with_conn(eval_url, body)
    assert rows(eval_url, "SELECT count(*), bool_and(awake) FROM member_state") == [(5, True)]
    assert rows(eval_url, "SELECT count(*) FROM member_memories") == [(0,)]
    assert rows(eval_url, "SELECT count(*) FROM world_contradictions") == [(0,)]
    assert rows(eval_url, "SELECT count(*) FROM eval_results") == [(1,)]


def test_run_stops_when_the_first_case_fails_on_the_backend(script, tmp_path, monkeypatch, capsys):
    """지원하지 않는 모델처럼 매번 같은 이유로 실패할 오류면 나머지 사례를 돌리지 않는다."""
    class Unsupported(fake_cli(FINE)):
        async def stream(self, system, prompt, on_usage=None):
            raise RuntimeError("model is not supported")
            yield ""

    monkeypatch.setattr(script, "CodexCLIBackend", Unsupported)
    rows = run_script(script, tmp_path, "--backend", "codex")
    assert len(rows) == 2 and "not supported" in rows[1]["error"]  # 머리줄 + 첫 사례
    assert "멈춤" in capsys.readouterr().out


def test_case_can_carry_what_the_member_remembers_of_the_fan():
    remembers = next(c for c in CASES if c.get("remembered"))
    backend = FakeBackend("응 / 시험 끝났어?")
    run_case(backend, case=remembers)
    assert all(m in backend.calls[0][1] for m in remembers["remembered"])
    forgets = next(c for c in CASES if c["reply"] == remembers["reply"] and not c.get("remembered"))
    assert forgets["member"] == remembers["member"] == "hiems"
