"""콘티 초안 흐름 시험. 모델은 가짜이고, 숨은 문장은 seed에서 골라 쓴다."""
import asyncio
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("langgraph", reason="production extra 없음")

from afterwhite import production
from afterwhite.canon import Audience, Canon
from afterwhite.guard import SPOILER_KEYWORDS, Guard, spoiler_hits
from afterwhite.llm import FakeBackend
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
canon = Canon.from_dict(SEED)
spec = load_spec(ROOT / "seed" / "personas.json")
LAST = max(e["seq"] for e in canon.episodes)
CAUGHT = next(f.statement for f in canon.hidden_from_fans(LAST) if spoiler_hits(f.statement, canon, LAST, None))
PRODUCTION_TERMS = ["복선", *(k for k, reveal in SPOILER_KEYWORDS.items() if reveal is None)]
OK = '{"violation": false, "reason": "맞음"}'
BAD = '{"violation": true, "reason": "판정-사유-표시"}'


class Replies(FakeBackend):
    """부를 때마다 다음 답을 준다. 마지막 답은 되풀이한다."""

    def __init__(self, *replies):
        super().__init__(replies[0])
        self.replies = replies

    async def stream(self, system, prompt, on_usage=None):
        self.reply = self.replies[min(len(self.calls), len(self.replies) - 1)]
        async for chunk in super().stream(system, prompt):
            yield chunk


def run(drafts=("컷 1. 비 오는 거리",), verdicts=(OK,), member_id=None):
    writer, judge = Replies(*drafts), Replies(*verdicts)
    conti = asyncio.run(production.draft_conti(Guard(canon, spec), SEED["stages"], writer, judge,
                                               member_id=member_id))
    return conti, writer.calls, judge.calls


def joined(calls):
    return "\n".join(system + "\n" + prompt for system, prompt in calls)


def test_draft_prompt_holds_only_the_allow_list():
    _, calls, _ = run()
    text = joined(calls)
    for f in canon.visible_facts(Audience.FAN, LAST):
        assert f.statement in text
    for member in spec["members"]:
        assert canon.entities[member]["name"] in text
        for key in ("fear", "outfit_quirk", "face"):
            assert canon.entities[member]["attrs"][key] not in text
    for stage in SEED["stages"]:
        assert (stage["name"] in text) == (stage["stage_no"] <= 2), stage["stage_no"]
        assert stage["summary"] not in text
    for decision in SEED["decisions"]:
        assert decision["decision"] not in text and decision["reason"] not in text


def test_member_option_only_picks_the_focus():
    _, [(_, plain)], _ = run()
    _, [(_, focused)], _ = run(member_id="otum")
    assert focused.replace(f"\n[중심 멤버] {canon.entities['otum']['name']}", "") == plain != focused
    with pytest.raises(ValueError):
        run(member_id="없는 멤버")


def test_passing_draft_ends_after_one_attempt():
    conti, writes, judged = run()
    assert (conti.draft, conti.violations, conti.attempts) == ("컷 1. 비 오는 거리", (), 1)
    assert len(writes) == len(judged) == 1


def test_violation_is_rewritten_with_the_kind_only():
    conti, writes, _ = run(drafts=("첫 초안 표시", "둘째 초안"), verdicts=(BAD, OK))
    assert (conti.draft, conti.violations, conti.attempts) == ("둘째 초안", (), 2)
    assert writes[1] != writes[0] and "어긋남" in writes[1][1]
    assert "첫 초안 표시" not in joined(writes[1:]) and "판정-사유-표시" not in joined(writes[1:])


def test_rewrites_stop_at_two_and_keep_the_last_violations():
    conti, writes, _ = run(drafts=("하나", "둘", "셋", "넷"), verdicts=(BAD,))
    assert len(writes) == conti.attempts == 3 and conti.draft == "셋"
    assert [v.kind for v in conti.violations] == ["contradiction"]


def test_hidden_draft_never_reaches_the_judge_or_the_rewrite():
    conti, writes, judged = run(drafts=(CAUGHT,))
    assert [v.kind for v in conti.violations] == ["hidden"] and judged == []
    later = joined(writes[1:])
    assert len(writes) == 3 and CAUGHT not in later
    assert all(hit not in later for hit in spoiler_hits(CAUGHT, canon, LAST, None))


@pytest.mark.parametrize("member_id", [None, *spec["members"]])
def test_no_prompt_holds_hidden_or_production_content(member_id):
    """초안·재작성·판정 프롬프트 전부."""
    _, writes, judged = run(drafts=(CAUGHT, "둘째", "셋째"), verdicts=(BAD,), member_id=member_id)
    assert len(writes) == 3 and len(judged) == 2
    text = joined(writes + judged)
    for f in canon.hidden_from_fans(LAST):
        assert f.statement not in text
    for term in PRODUCTION_TERMS:
        assert term not in text


def test_unreadable_verdict_is_not_a_pass():
    conti, writes, _ = run(verdicts=("괜찮아 보여",))
    assert [v.kind for v in conti.violations] == ["unjudged"] and len(writes) == 3


def test_empty_draft_is_an_error():
    with pytest.raises(RuntimeError):
        run(drafts=("  \n",))


@pytest.mark.parametrize("verdict,code,result", [(OK, 0, "통과"), (BAD, 1, "통과 못 함")])
def test_script_saves_the_last_draft_and_reports_failure_by_exit_code(tmp_path, monkeypatch, verdict, code, result):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # seed의 결정만 쓴다. DB 경로는 아래 시험이 본다
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    module_spec = importlib.util.spec_from_file_location("draft_conti_script", ROOT / "scripts" / "draft_conti.py")
    script = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(script)
    fake = Replies(*["컷 1. 비 오는 거리", verdict] * 3)
    monkeypatch.setattr(script, "backend_for", lambda name, model: fake)

    assert asyncio.run(script.main(["--member", "otum"], out_dir=tmp_path)) == code
    [saved] = tmp_path.glob("conti-*.md")
    text = saved.read_text(encoding="utf-8")
    assert f"- 결과: {result}\n" in text and "컷 1. 비 오는 거리" in text
    assert ("contradiction" in text) == bool(code)


def test_script_reads_the_decision_log_from_the_database_when_there_is_one(tmp_path, monkeypatch, db_url):
    import psycopg

    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("INSERT INTO decisions (decided_on, decision, reason, rejected) VALUES "
                     "('2026-12-20', 'd', 'r', '[{\"option\": \"새 버린 안\", \"why_rejected\": \"이유\"}]')")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    module_spec = importlib.util.spec_from_file_location("draft_conti_script", ROOT / "scripts" / "draft_conti.py")
    script = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(script)
    fake = Replies("컷 1. 비 오는 거리", OK)
    monkeypatch.setattr(script, "backend_for", lambda name, model: fake)
    asyncio.run(script.main([], out_dir=tmp_path))
    prompt = fake.calls[0][1]
    assert "새 버린 안" in prompt and "날개" not in prompt  # seed가 아니라 DB의 로그다


def loaded_after_importing(*modules):
    """새 인터프리터에서 import한 뒤 올라온 제작 쪽 모듈."""
    code = (f"import sys, {', '.join(modules)}\n"
            "print(sorted({'afterwhite.production', 'langgraph'} & set(sys.modules)))")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                          check=True).stdout.strip()


def test_broadcast_path_does_not_load_production():
    pytest.importorskip("fastapi", reason="server extra 없음")
    assert loaded_after_importing("afterwhite.server", "afterwhite.broadcast", "afterwhite.replies") == "[]"
    # 위의 빈 목록이 헛돌지 않는지: production을 올리면 둘 다 잡힌다
    assert loaded_after_importing("afterwhite.production") == "['afterwhite.production', 'langgraph']"


# 버린 안: 결정 로그의 rejected만 쓴다. 결정 문장·이유에는 제작 전용 낱말이 섞여 있다 ----------
REJECTED = [f"{r['option']} — {r['why_rejected']}" for d in SEED["decisions"] for r in d.get("rejected", [])]


def test_draft_and_judge_prompts_list_the_rejected_options():
    _, writes, judged = run()
    for line in REJECTED:
        assert line in writes[0][1] and line in judged[0][1]
    assert "버린 안" in judged[0][0]


def test_rejected_option_in_draft_is_caught_without_the_judge():
    conti, writes, judged = run(drafts=("컷 1. 등 뒤로 날개가 펼쳐진다", "컷 1. 비 오는 거리"), verdicts=(OK,))
    assert (conti.draft, conti.violations, conti.attempts) == ("컷 1. 비 오는 거리", (), 2)
    assert len(judged) == 1  # 코드로 걸린 초안은 판정 모델에 보내지 않는다
    assert "버린 안을 다시 씀" in writes[1][1] and "등 뒤로 날개" not in writes[1][1]


def test_rejected_options_stay_out_of_the_broadcast_judge():
    judge = FakeBackend(OK)
    asyncio.run(Guard(canon, spec).canon_violations("오늘 산책했어", member_id="ver", published_seq=3, judge=judge))
    [(system, prompt)] = judge.calls
    assert "버린 안" not in system + prompt
    assert not any(r.split(" — ")[0] in prompt for r in REJECTED)


def test_rejected_option_with_hidden_words_never_reaches_a_prompt():
    seed = json.loads(json.dumps(SEED))
    seed["decisions"][0]["rejected"].append({"option": "소매의 별 자국", "why_rejected": "너무 이름"})
    hidden = Canon.from_dict(seed)
    writer, judge = Replies("컷 1. 비"), Replies(OK)
    asyncio.run(production.draft_conti(Guard(hidden, spec), seed["stages"], writer, judge))
    text = joined(writer.calls + judge.calls)
    assert "별 자국" not in text and REJECTED[0] in text
