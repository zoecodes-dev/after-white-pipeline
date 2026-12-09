"""게이트와 개인 정보 패턴 시험. 숨은 문장은 seed에서 골라 쓴다."""
import asyncio
from pathlib import Path

import pytest

from afterwhite import broadcast, guard
from afterwhite.canon import Audience, Canon
from afterwhite.guard import Guard, personal_info_hits, spoiler_hits
from afterwhite.llm import FakeBackend
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]
canon = Canon.load(ROOT / "seed" / "canon.json")
spec = load_spec(ROOT / "seed" / "personas.json")
GATE = Guard(canon, spec)
CAUGHT = [f for f in canon.hidden_from_fans(0) if spoiler_hits(f.statement, canon, 0, "ver")]


def violations(text, *, member="ver", seq=0, reply='{"violation": false, "reason": "맞음"}'):
    judge = FakeBackend(reply)
    found = asyncio.run(GATE.canon_violations(text, member_id=member, published_seq=seq, judge=judge))
    return [v.kind for v in found], judge.calls


def test_hidden_text_never_reaches_the_judge():
    """회귀: 걸린 글은 어떤 모델 프롬프트에도 넣지 않는다."""
    kinds, calls = violations(CAUGHT[0].statement, member="anjo")
    assert kinds == ["hidden"] and calls == []


@pytest.mark.parametrize("seq", range(0, 9))
def test_judge_prompt_never_contains_hidden_facts(seq):
    for member in (*spec["members"], None):
        _, [(system, prompt)] = violations("거기 비 와?", member=member, seq=seq if member else None)
        assert "별 자국" not in system + prompt and "복선" not in system + prompt
        for f in canon.hidden_from_fans(seq if member else 8):
            assert f.statement not in system + prompt


def test_judge_verdict_becomes_a_contradiction():
    assert violations("거기 비 와?")[0] == []
    assert violations("거기 비 와?", reply='```json\n{"violation": true, "reason": "반대"}\n```')[0] == ["contradiction"]


@pytest.mark.parametrize("reply", ["괜찮아 보여", '{"violation": "false"}', "[]", "{깨짐}", ""])
def test_unreadable_verdict_is_unjudged(reply):
    assert violations("거기 비 와?", reply=reply)[0] == ["unjudged"]


def test_judge_failure_is_unjudged():
    class Broken:
        name = "broken"

        async def stream(self, system, prompt, on_usage=None):
            raise RuntimeError("끊김")
            yield

    found = asyncio.run(GATE.canon_violations("거기 비 와?", member_id="ver", published_seq=0, judge=Broken()))
    assert [v.kind for v in found] == ["unjudged"]


def test_conti_mode_uses_the_last_release_point():
    """콘티 모드: 공개 전 편의 내용은 되고, 제작 전용만 걸린다. 판정에는 공개될 정본 전부를 넣는다."""
    later = next(k for k, reveal in guard.SPOILER_KEYWORDS.items() if reveal == 8)
    assert violations(later, member=None, seq=None)[0] == []
    production = next(k for k, reveal in guard.SPOILER_KEYWORDS.items() if reveal is None)
    assert violations(production, member=None, seq=None) == (["hidden"], [])
    _, [(_, prompt)] = violations("거기 비 와?", member=None, seq=None)
    assert all(f.statement in prompt for f in canon.visible_facts(Audience.FAN, 8))


def test_broadcast_uses_the_moved_spoiler_check():
    assert broadcast.spoiler_hits is guard.spoiler_hits


@pytest.mark.parametrize("seq", range(0, 9))
def test_hidden_hits_is_the_keyword_check(seq):
    for f in canon.facts:
        for member_id in ("anjo", None):
            got = asyncio.run(GATE.hidden_hits(f.statement, member_id, seq))
            assert got == spoiler_hits(f.statement, canon, seq, member_id)


def test_check_message_passes_ordinary_talk_and_blocks_hidden():
    assert asyncio.run(GATE.check_message("거기 비 와?", "hanbi", 0, "오늘 힘들었어")) == []
    assert CAUGHT
    assert asyncio.run(GATE.check_message(CAUGHT[0].statement, "anjo", 0, None))


@pytest.mark.parametrize("text,value", [
    ("내 이름은 민지야", "민지"),
    ("제 이름은 김서연이에요", "김서연"),
    ("나 민지야 반가워", "민지"),
    ("한빛고등학교 다녀", "한빛고등학교"),
    ("나 한빛고 2학년인데", "한빛고"),
    ("마포구에 살아", "마포구"),
    ("망원동에서 살고 있어", "망원동"),
    ("나는 민지야", "민지"),
    ("저는 김민지예요", "김민지"),
    ("난 민지야", "민지"),
    ("난 지영이야", "지영"),
    ("이름은 민지", "민지"),
    ("마포구 거주", "마포구"),
    ("마포구에서 자취 중", "마포구"),
    ("서울 살아", "서울"),
    ("서울에서 자취해", "서울"),
    ("망원동 살고 있어", "망원동"),
    ("한빛고야", "한빛고"),
])
def test_personal_info_hits_returns_the_phrase(text, value):
    assert value in personal_info_hits(text)


@pytest.mark.parametrize("text", [
    "시험 기간이라 힘들어", "나 오늘 피곤해", "다시 살아난 기분이야", "혼자 사는 건 어때", "너 최고야", "학교 다녀왔어",
    "나는 괜찮아", "난 아니야", "나는 학생이야", "난 별로야", "나는 처음이야", "난 진짜야", "나는 그런거야",
    "난 공부중이야", "내 이름은 뭐게", "이름은 비밀이야", "다시 살아", "친구 사는 곳", "운동 살살 해", "아이고야",
    "그렇다고야", "냉장고야", "나는 위드야", "난 팬이야", "나 혼자야",
])
def test_personal_info_hits_leaves_ordinary_talk(text):
    assert personal_info_hits(text) == []


def test_personal_info_hits_leaves_member_names():
    """멤버가 자기를 말하는 것은 개인 정보가 아니다. 이름 목록은 seed를 따른다."""
    names = [n for m in spec["members"] for n in (canon.entities[m]["name"], *canon.entities[m]["aliases"])]
    for name in names:
        for text in (f"나는 {name}야", f"난 {name}이야", f"저는 {name}예요", f"내 이름은 {name}", f"나 {name}야"):
            assert personal_info_hits(text) == [], text
