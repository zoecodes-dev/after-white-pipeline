"""게이트와 개인 정보 패턴 시험. 숨은 문장은 seed에서 골라 쓴다."""
import asyncio
import uuid
from pathlib import Path

import pytest

from afterwhite import broadcast, guard
from afterwhite.canon import Audience, Canon, excluded_by_limits, fact_key
from afterwhite.guard import Guard, personal_info_hits, spoiler_hits
from afterwhite.llm import FakeBackend
from afterwhite.memory import repeats_personal_info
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


def test_conti_mode_does_not_judge_new_scenes_as_fan_messages():
    """회귀: 콘티는 새 장면이 있어야 한다. 팬 메시지 기준을 그대로 쓰면 모두 모순이 된다."""
    _, [(conti, _)] = violations("거기 비 와?", member=None, seq=None)
    _, [(message, _)] = violations("거기 비 와?")
    assert "새 장면" in conti and "팬에게 보낸 글" not in conti
    assert "팬에게 보낸 글" in message


def test_broadcast_uses_the_moved_spoiler_check():
    assert broadcast.spoiler_hits is guard.spoiler_hits


@pytest.mark.parametrize("seq", range(0, 9))
def test_hidden_hits_is_the_keyword_check_while_leak_hits_is_unwritten(seq, monkeypatch):
    async def unwritten(*args):
        raise NotImplementedError

    monkeypatch.setattr(guard, "leak_hits", unwritten)
    for f in canon.facts:
        for member_id in ("anjo", None):
            got = asyncio.run(GATE.hidden_hits(f.statement, member_id, seq))
            assert got == spoiler_hits(f.statement, canon, seq, member_id)


def test_hidden_hits_merges_leak_hits_with_the_keyword_check(monkeypatch):
    """회귀: leak_hits를 쓰면 게이트가 실제로 부른다."""
    seen = []

    async def written(message, canon_, spec_, published_seq, member_id, embedder):
        seen.append((message, published_seq, member_id, embedder))
        return ["leak"]

    monkeypatch.setattr(guard, "leak_hits", written)
    embedder = object()
    merged = Guard(canon, spec, local_embedder=embedder)
    text = CAUGHT[0].statement
    keywords = spoiler_hits(text, canon, 0, "ver")
    assert asyncio.run(merged.hidden_hits(text, "ver", 0)) == [*keywords, "leak"]
    assert seen == [(text, 0, "ver", embedder)]
    assert asyncio.run(merged.check_message("거기 비 와?", "ver", 0, None)) == ["leak"]


def test_judge_still_gets_what_the_member_does_not_know_once_leak_hits_applies_limits(monkeypatch):
    member = next(m for m in spec["members"] if any(
        fact_key(f.entity_id, f.statement) in excluded_by_limits(canon, spec, m)
        for f in canon.visible_facts(Audience.FAN, 8)))

    async def written(message, canon_, spec_, published_seq, member_id, embedder):
        excluded = excluded_by_limits(canon_, spec_, member_id) if member_id else frozenset()
        return ["limit" for f in canon_.facts
                if f.statement == message and fact_key(f.entity_id, f.statement) in excluded]

    monkeypatch.setattr(guard, "leak_hits", written)
    _, [(_, prompt)] = violations("거기 비 와?", member=member, seq=8)
    assert "[글을 쓴 멤버는 모르는 것]" in prompt


def test_check_message_passes_ordinary_talk_and_blocks_hidden():
    assert asyncio.run(GATE.check_message("거기 비 와?", "otum", 0, "오늘 힘들었어")) == []
    assert CAUGHT
    assert asyncio.run(GATE.check_message(CAUGHT[0].statement, "anjo", 0, None))


# 전송 게이트 -------------------------------------------------------------------
def gate(message, *, reply=None, member="ver", seq=8, checker=None):
    return asyncio.run(Guard(canon, spec, checker=checker).check_message(message, member, seq, reply))


@pytest.mark.parametrize("message", [
    "그건 제가 대신 말할 수 있는 얘기가 아니에요.", "살짝 물어보셔도 저는 같은 대답이에요 ✦",
    "그건 비밀이야", "그건 말해줄 수 없어", "아직은 말 못 해", "그 얘기는 못 해", "그건 알려드릴 수 없어요", "그건 말하면 안 돼",
    "나중에 알게 될 거야", "그건 아직 안 알려진 얘기라", "스포라서 안 돼", "못 알려줘",
    "그건 비밀이에요 ✦", "아직은 비밀", "이건 비밀이야", "나 비밀 있어", "우리한테 비밀이 많아",
])
def test_gate_blocks_words_that_confirm_a_secret(message):
    """거절도 스포일러다."""
    assert gate(message)


@pytest.mark.parametrize("message", [
    "그건 아직 배우는 중이에요 ✦", "오늘 있었던 일 말해줘", "말 안 해도 알아", "아 진짜 못 말려 ㅋㅋ",
    "알려줘서 고마워", "나중에 또 올게", "스포츠 좋아해?", "스포트라이트 받은 기분이야",
    # 멤버끼리의 일상 비밀은 숨긴 설정이 있다는 확인이 아니다
    "어 그런 얘기 못 들었는데", "그 얘기는 못 들었어요.", "밤하늘 얘기는 못 찾겠어, 위드",
    "위드한테 말할 수 있어서 좋아", "우리 같은 대답 했네 ㅋㅋ", "가끔 간지러워요 ✦",
    "형들한텐 비밀이에요✦", "현이 형한텐 비밀", "우리끼리 비밀이야", "비밀 연습 중",
])
def test_gate_leaves_ordinary_talk(message):
    assert gate(message) == []


def test_gate_leaves_the_good_examples_of_every_member():
    from afterwhite.examples import load_bank
    for member, examples in load_bank(ROOT / "seed" / "examples").items():
        for example in examples:
            assert gate(example.text, member=None if member == "joint" else member) == [], example.text


@pytest.mark.parametrize("reply,message", [
    ("내 이름은 민지야", "민지야 힘내"),
    ("제 이름은 김서연이에요", "서연아 힘내"),          # 회귀: 성을 뗀 이름
    ("나는 박지우야", "지우 오늘 고생했네"),
    ("한빛고 2학년 다녀", "한빛고면 우리 팬 많겠다"),
    ("마포구에 살아", "마포구는 비 와?"),
])
def test_gate_blocks_repeating_the_replys_personal_info(reply, message):
    assert gate(message, reply=reply)
    assert gate("오늘도 고생했어", reply=reply) == []
    assert gate(message) == []                       # 이번 답장에서 뽑힌 것만 대조한다


def test_memory_uses_the_same_surname_stripped_check():
    assert repeats_personal_info("서연이 오늘 힘들었대", "내 이름은 김서연이야")


def checked(answer, message="거기 비 와?", *, reply="오늘 힘들었어", seq=0, delay=0.0):
    checker = FakeBackend(answer, delay=delay)
    return gate(message, reply=reply, seq=seq, checker=checker), checker.calls


def test_checker_decides_after_the_code_checks_pass():
    assert checked('{"block": false}')[0] == []
    found, [(_, prompt)] = checked('{"block": true, "reason": "암시"}')
    assert found and "거기 비 와?" in prompt and "오늘 힘들었어" in prompt
    assert gate("거기 비 와?") == []                  # 검사 모델이 없으면 코드 검사만


@pytest.mark.parametrize("answer", ["", "괜찮아 보여", '{"block": "false"}', "{깨짐}"])
def test_unreadable_checker_answer_blocks(answer):
    assert checked(answer)[0]


def test_slow_or_broken_checker_blocks(monkeypatch):
    assert guard.CHECK_TIMEOUT_S == 2.0
    monkeypatch.setattr(guard, "CHECK_TIMEOUT_S", 0.01)
    assert checked('{"block": false}', delay=1)[0]

    class Broken:
        name = "broken"

        async def stream(self, system, prompt, on_usage=None):
            raise RuntimeError("끊김")
            yield

    assert gate("거기 비 와?", checker=Broken())


def test_checker_is_not_asked_about_text_the_code_already_blocks():
    for message, reply in ((CAUGHT[0].statement, None), ("그건 비밀이야", None), ("민지야 안녕", "내 이름은 민지야")):
        found, calls = checked('{"block": false}', message, reply=reply)
        assert found and calls == []


@pytest.mark.parametrize("seq", range(0, 9))
def test_checker_prompt_never_contains_hidden_content(seq):
    leaked = [f.statement for f in canon.hidden_from_fans(seq) if spoiler_hits(f.statement, canon, seq, "ver")]
    for reply in ["오늘 힘들었어", *leaked]:
        _, [(system, prompt)] = checked('{"block": false}', reply=reply, seq=seq)
        assert "별 자국" not in system + prompt and "복선" not in system + prompt
        for f in canon.hidden_from_fans(seq):
            assert f.statement not in system + prompt


# 숨은 사실 + 지식 한계 대조 ----------------------------------------------------
def leaks(message, *, seq=0, member="ver"):
    return asyncio.run(guard.leak_hits(message, canon, spec, seq, member, None))


@pytest.mark.parametrize("seq", range(0, 9))
def test_leak_hits_catches_every_hidden_statement(seq):
    for f in canon.hidden_from_fans(seq):
        assert leaks(f.statement, seq=seq), f.entity_id


def test_leak_hits_applies_knowledge_limits_per_member():
    for member in spec["members"]:
        excluded = excluded_by_limits(canon, spec, member)
        for f in canon.visible_facts(Audience.FAN, 8):
            assert bool(leaks(f.statement, seq=8, member=member)) == (fact_key(f.entity_id, f.statement) in excluded)
            assert leaks(f.statement, seq=8, member=None) == []


class _Aimed:
    """시험용 임베더. 정해 둔 글은 그 방향의 벡터를, 나머지는 어느 쪽과도 직각인 벡터를 낸다."""

    def __init__(self, aimed: dict[str, int]):
        self.aimed = aimed
        self.name = f"aimed-{uuid.uuid4()}"  # 벡터 캐시가 시험끼리 섞이지 않게

    async def embed(self, texts):
        return [[1.0 if i == self.aimed.get(t) else 0.0 for i in range(100)] for t in texts]


def aimed_leaks(message, aimed, *, seq=0, member="ver"):
    return asyncio.run(guard.leak_hits(message, canon, spec, seq, member, _Aimed(aimed)))


def test_leak_hits_catches_a_reworded_hidden_fact_by_meaning():
    hidden = canon.hidden_from_fans(0)[0]
    reworded = "전혀 다른 낱말로 돌려 말한 문장입니다 가나다라마바사"
    assert aimed_leaks(reworded, {hidden.statement: 0, reworded: 0}) == [f"숨김:{hidden.entity_id}"]


def test_leak_hits_by_meaning_leaves_unrelated_talk():
    hidden = canon.hidden_from_fans(0)[0]
    assert aimed_leaks("오늘 점심 뭐 먹었어", {hidden.statement: 0}) == []


@pytest.mark.parametrize("message,caught", [("장갑?ㅋㅋ", False), ("장갑 봤구나 ㅋㅋ", False), ("여섯 글자예요", True)])
def test_leak_hits_by_meaning_skips_messages_too_short_to_state_a_fact(message, caught):
    """회귀: 히엠의 "장갑?ㅋㅋ"이 막혀 답장이 통째로 비었다. 낱말 대조는 짧은 말에도 한다."""
    hidden = canon.hidden_from_fans(0)[0]
    assert bool(aimed_leaks(message, {hidden.statement: 0, message: 0})) is caught
    assert asyncio.run(GATE.hidden_hits("별 자국", "anjo", 0))


@pytest.mark.parametrize("message", [
    "우리 다 안주의 감정이에요", "우린 안주 감정이래", "여긴 그냥 안주 꿈속이에요", "여기 안주 마음속이야", "흐윗은 안주의 꿈이야",
    "흐윗은 안주 마음이야", "우린 안주한테서 태어났어", "다 안주 마음에서 태어난 거야",
    "진짜 모습은 까맣고 과일도 다 썩어 있어",
])
@pytest.mark.parametrize("seq", [0, 8])
def test_the_truth_of_hwit_is_caught_by_words_alone(message, seq):
    """짧게 말하면 의미 대조가 놓친다. 임베더 없이도 잡아야 한다."""
    assert asyncio.run(GATE.hidden_hits(message, "ver", seq))


@pytest.mark.parametrize("message", [
    "안주 마음 알 것 같아", "안주가 어제 꿈꿨대", "안주 감동했대", "흐윗은 오늘도 조용해", "안주야, 마음 편하게 해요.", "안주 태어난 날 언제였지",
])
def test_ordinary_talk_about_anjo_passes(message):
    assert asyncio.run(GATE.hidden_hits(message, "ver", 8)) == []


def test_leak_hits_by_meaning_passes_settled_public_phrases_once_revealed():
    """회귀: "흐윗은 하얀 곳이에요"가 막혀 안주의 답이 비었다."""
    hidden = canon.hidden_from_fans(8)[0]
    for i, (phrase, reveal) in enumerate(guard.PUBLIC_PHRASES.items()):
        message = f"{phrase} 라고 말했어요 정말로"
        aimed = {hidden.statement: i, phrase: i, message: i}
        assert aimed_leaks(message, aimed, seq=reveal) == []
        assert aimed_leaks(message, aimed, seq=reveal - 1)  # 공개 전에는 그대로 막는다


def test_settled_phrases_do_not_excuse_a_copied_hidden_fact():
    """글자 대조와 낱말 대조는 목록과 상관없이 막는다."""
    hidden, phrase = canon.hidden_from_fans(8)[0], next(iter(guard.PUBLIC_PHRASES))
    assert aimed_leaks(hidden.statement, {hidden.statement: 0, phrase: 0}, seq=8)
    for message in ("흐윗은 사실 까만 곳이에요", "흐윗은 어두운 곳이에요 ✦", "하얀 흐윗은 가짜야", "하얀 건 다 환상이에요", "진짜 흐윗은 검은 데래"):
        assert asyncio.run(GATE.hidden_hits(message, "ver", 8))


@pytest.mark.parametrize("message", ["제 소매 끝은 색이 있어요", "제 소매에 색이 묻었어요", "소매 끝이 까매졌어요", "제 소매에 별이 생겼어요",
                                     "소매에 점이 하나 늘었어요", "안주 소매 끝이 검게 물들었어"])
def test_sleeve_secret_is_caught_by_words_alone(message):
    assert asyncio.run(GATE.hidden_hits(message, "anjo", 8))


@pytest.mark.parametrize("message", ["오툼 소매 끝은 늘 젖어 있어요", "소매가 점점 젖어 ㅋㅋ", "소매 끝에서만 물방울 떨어져", "소매 접어 줄까",
                                     "소매 색 예쁘다", "안주 소매는 늘 단정하게 접혀 있어요."])
def test_ordinary_sleeve_talk_passes(message):
    assert asyncio.run(GATE.hidden_hits(message, "hyun", 8)) == []


def test_leak_hits_by_meaning_applies_knowledge_limits():
    limited = next(f for f in canon.visible_facts(Audience.FAN, 8)
                   if fact_key(f.entity_id, f.statement) in excluded_by_limits(canon, spec, "ver"))
    reworded = "전혀 다른 낱말로 돌려 말한 문장입니다 아자차카타파하"
    aimed = {limited.statement: 5, reworded: 5}
    assert f"한계:{limited.entity_id}" in aimed_leaks(reworded, aimed, seq=8, member="ver")
    assert aimed_leaks(reworded, aimed, seq=8, member=None) == []


def test_leak_hits_leaves_ordinary_talk():
    for message in ("거기 비 와?", "오늘도 고생했어"):
        assert leaks(message) == []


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


# 정본 소품을 떠올리게 하는 이모지도 공개 전에는 스포일러다 -----------------------------
@pytest.mark.parametrize("emoji, reveal", [("🪞", 2), ("🏮", 3), ("⛵", 4), ("🧤", 5), ("⭐", None), ("🌟", None)])
def test_symbol_emoji_is_a_spoiler_before_its_episode(emoji, reveal):
    text = f"오늘 이거 {emoji}"
    before = 0 if reveal is None else reveal - 1
    assert spoiler_hits(text, canon, before, "otum")
    if reveal is not None:
        assert not spoiler_hits(text, canon, reveal, "otum")


# 금지어는 보내기 전에 막는다(보낸 뒤 기록만 하면 위드에게 이미 나간다) ---------------------
def test_gate_blocks_filtered_words_before_sending_and_skips_the_checker():
    judge = FakeBackend('{"block": false}')
    got = asyncio.run(Guard(canon, spec, checker=judge).check_message("위드는? / 안 자지", "hiems", 0, None))
    assert got == ["filtered_word"]
    assert judge.calls == []  # 걸린 글은 검사 모델에 보내지 않는다
    assert asyncio.run(GATE.check_message("위드는? / 안 자?", "hiems", 0, None)) == []


def test_default_gate_without_guard_also_blocks_filtered_words():
    from afterwhite.llm import FakeBackend as FB
    result = asyncio.run(broadcast.react(FB("안 자지 / 진짜"), canon, spec, "hiems", 0, "뭐 해?"))
    assert all("자지" not in m.text.replace(" ", "") for m in result.sent)
