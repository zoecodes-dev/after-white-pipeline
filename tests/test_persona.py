import json
from pathlib import Path

import pytest

from afterwhite.canon import Audience, Canon
from afterwhite.checks import check, register_of
from afterwhite.persona import load_spec, system_card, turn_reminder
from afterwhite.world import Claim, MemberEvent, WorldState

ROOT = Path(__file__).resolve().parents[1]
MEMBERS = ["ver", "otum", "hyun", "hiems", "anjo"]


@pytest.fixture(scope="module")
def canon():
    return Canon.load(ROOT / "seed" / "canon.json")


@pytest.fixture(scope="module")
def spec():
    return load_spec(ROOT / "seed" / "personas.json")


# 명세 자체 ------------------------------------------------------------------
def test_spec_valid(spec):
    assert spec["fan_name"]["ko"] == "위드"
    assert spec["members"]["otum"]["uses_neo"]
    assert not any(spec["members"][m]["uses_neo"] for m in ["ver", "hyun", "hiems", "anjo"])


def test_spec_v2_layers(spec):
    assert spec["meta"]["spec_version"] == 2
    for mid, m in spec["members"].items():
        assert "quirks" not in m and "good" not in m["examples"]
        assert set(m["surface"]["toward_members"]) == set(MEMBERS) - {mid}
        assert m["surface"]["typing"] and m["cover"] and m["leaks"]
        assert m["fear_topics"] and "max_leaks_per_broadcast" not in m
    assert spec["members"]["hiems"]["role"] == "리더(다정형)"
    assert spec["members"]["hyun"]["role"] == "연습반장·군기반장"


def test_quirk_count_limit_is_gone(spec):
    import copy
    from afterwhite.persona import validate_spec
    s = copy.deepcopy(spec)
    s["members"]["otum"]["surface"]["typing"] += ["셋째 습관", "넷째 습관"]
    validate_spec(s)


# 예시 은행의 좋은 예·명세의 나쁜 예가 곧 검사기의 정답지 -----------------------
@pytest.mark.parametrize("member_id", MEMBERS)
def test_good_examples_pass(spec, member_id):
    from afterwhite.examples import load_bank
    for ex in load_bank(ROOT / "seed" / "examples")[member_id]:
        assert check(member_id, ex.text, spec, ex.context) == [], ex.text


@pytest.mark.parametrize("member_id", MEMBERS)
def test_bad_examples_fail(spec, member_id):
    for ex in spec["members"][member_id]["examples"]["bad"]:
        assert check(member_id, ex["text"], spec, ex["context"]), ex["text"]


def test_register_detection():
    assert register_of("오늘 생각났어요") == "jondaet"
    assert register_of("생각났어") == "banmal"
    assert register_of("아 잠깐") == "neutral"


def test_fear_tells_are_not_drift(spec):
    # 두려움을 건드린 맥락에서 안주의 ✦가 사라지는 건 정상, 맥락 없이 사라지면 드리프트
    assert check("anjo", "죄송해요", spec, {"fear_touched": True}) == []
    assert any(v.code == "no_star" for v in check("anjo", "죄송해요", spec, {}))


def test_reaction_does_not_call_fans_person(spec):
    vs = check("hiems", "시험 본다던 사람… 잘 봤어…?", spec, {"reacting": True})
    assert any(v.code == "fan_called_person" for v in vs)
    assert check("hiems", "시험 본다던 위드… 잘 봤어…?", spec, {"reacting": True}) == []


# 프롬프트: 공개 범위와 장소 --------------------------------------------------
@pytest.mark.parametrize("seq", range(0, 9))
@pytest.mark.parametrize("member_id", MEMBERS)
def test_prompt_never_contains_hidden_facts(canon, spec, member_id, seq):
    card = system_card(canon, spec, member_id, seq)
    for f in canon.hidden_from_fans(seq):
        assert f.statement not in card


@pytest.mark.parametrize("member_id", MEMBERS)
def test_no_production_terms_in_prompt(canon, spec, member_id):
    # 실제로 잡힌 누설: 안주 버릇 설명에 '별 자국 복선'이 들어가 있었다.
    # 별 자국은 4단계 회수 전까지 제작 전용이다.
    for seq in range(0, 9):
        card = system_card(canon, spec, member_id, seq) + turn_reminder(spec, member_id)
        assert "별 자국" not in card
        assert "복선" not in card


def test_production_only_relationship_hidden(canon, spec):
    for seq in range(0, 9):
        assert "두고 온 사람" not in system_card(canon, spec, "otum", seq)
        assert "첫 반말" not in system_card(canon, spec, "anjo", seq)


def test_member_does_not_know_what_fans_know(canon, spec):
    # 07 이후 위드는 거울 조각이 호수의 조각인 걸 알지만, 베르는 모른다
    assert "호수의 조각" not in system_card(canon, spec, "ver", 8)


def test_anjo_alone_after_08(canon, spec):
    assert "혼자" not in system_card(canon, spec, "anjo", 7)
    assert "혼자" in system_card(canon, spec, "anjo", 8)
    assert "닿지 않는다" in system_card(canon, spec, "otum", 8)


# 사실 공급원: 받은 문장도 다시 거른다 ----------------------------------------
@pytest.mark.parametrize("seq", range(0, 9))
@pytest.mark.parametrize("member_id", MEMBERS)
def test_leaky_fact_source_cannot_put_hidden_facts_in_card(canon, spec, member_id, seq):
    # 회귀: DB 사본이 낡아 모든 문장이 올라와도 카드는 "전부 넣기"와 같아야 한다
    leaked = [f.statement for f in canon.facts]
    card = system_card(canon, spec, member_id, seq, facts=leaked)
    for f in canon.hidden_from_fans(seq):
        assert f.statement not in card
    assert card == system_card(canon, spec, member_id, seq)


def test_card_holds_only_the_given_facts_in_rank_order(canon, spec):
    first, second, third = [f.statement for f in canon.visible_facts(Audience.FAN, 6)][:3]
    card = system_card(canon, spec, "otum", 6, facts=[second, first, second])
    assert f"- {second}\n- {first}" in card
    assert card.count(second) == 1 and third not in card


def test_card_with_no_facts_stays_off_the_world(canon, spec):
    card = system_card(canon, spec, "otum", 8, facts=[])
    assert "세계 이야기는 하지 않는다" in card
    assert not any(f.statement in card for f in canon.facts)


def test_turn_reminder_is_short(spec):
    for m in MEMBERS:
        assert len(turn_reminder(spec, m)) < 200


# 세계 상태: 같은 공간, 멤버 간 모순 ------------------------------------------
def test_interjection_blocked_across_worlds(spec):
    before = WorldState.initial(spec, published_seq=7)
    after = WorldState.initial(spec, published_seq=8)
    assert before.can_interject("hiems", "anjo")
    assert not after.can_interject("hiems", "anjo")
    assert after.can_interject("hiems", "otum")
    # 안주는 넷을 볼 수 있지만, 넷은 안주를 듣지 못한다
    assert after.can_hear("anjo", "otum")
    assert not after.can_hear("otum", "anjo")


def test_sleeping_member_contradiction(spec):
    w = WorldState.initial(spec, published_seq=3)
    w.members["hiems"].awake = False
    assert w.check_claim(Claim("otum", "hiems", "awake", False)) == []
    assert w.check_broadcast("hiems")  # 자는데 방송하면 모순
    w.members["hiems"].awake = True
    assert w.check_claim(Claim("otum", "hiems", "awake", False))  # 깨어 있는데 잔다고 하면 모순


def test_shared_event_across_worlds_is_inconsistent(spec):
    w = WorldState.initial(spec, published_seq=8)
    ok = MemberEvent("e1", "현이 베르 단추를 채우려다 실패", ["hyun", "ver"],
                     {"ver": "아 잠깐 / 현이 형이 단추를", "hyun": "베르 단추는 포기했어요.", "otum": "둘이 또 싸움 ㅋㅋ"})
    bad = MemberEvent("e2", "안주와 오툼이 같이 장난침", ["anjo", "otum"])
    assert w.check_event_consistency(ok) == []
    assert w.check_event_consistency(bad)


def test_same_weather_for_same_place(spec):
    w = WorldState.initial(spec, published_seq=8)
    assert w.weather_at("otum") == w.weather_at("hiems")
    assert w.weather_at("anjo") != w.weather_at("otum")


# v2 카드: 평소가 먼저, 두려움은 말하지 않는다 ------------------------------------
@pytest.mark.parametrize("member_id", MEMBERS)
def test_card_leads_with_everyday_layer(canon, spec, member_id):
    card = system_card(canon, spec, member_id, 3)
    assert card.index("[평소]") < card.index("[두려움]")
    assert "[숨기는 법]" in card and "거의 꺼내지 않는다" in card
    assert "진지하게 그냥 말해도 된다" in card  # 실제 사람처럼, 가끔은 두려움을 말로 꺼낸다


def test_card_carries_roles(canon, spec):
    assert "리더(다정형)" in system_card(canon, spec, "hiems", 3)
    assert "연습반장·군기반장" in system_card(canon, spec, "hyun", 3)


@pytest.mark.parametrize("member_id", MEMBERS)
def test_card_never_holds_band_secret_or_design_names(canon, spec, member_id):
    for seq in range(0, 9):
        text = system_card(canon, spec, member_id, seq) + turn_reminder(spec, member_id)
        for word in ("안주의 색", "다섯 번째", "봄빛", "겨울결", "production_note"):
            assert word not in text


# 검사기 v2: 타자 습관은 메시지마다, 두려움 표현은 방송 단위로 ------------------------
from afterwhite.checks import broadcast_issues  # noqa: E402


def test_ver_everyday_message_needs_no_hesitation(spec):
    assert check("ver", "오늘 연습 끝났어요 / 배고파", spec) == []
    assert check("ver", "오늘 연습 끝났어요", spec) == []


def test_hyun_praise_needs_no_reask(spec):
    assert check("hyun", "고마워요.", spec, {"praised": True}) == []


def test_typing_habits_still_checked(spec):
    assert any(v.code == "register" for v in check("ver", "오늘 연습 끝났어", spec))
    assert any(v.code == "register" for v in check("otum", "밥 먹었어요", spec))
    assert any(v.code == "punctuation" for v in check("hyun", "오늘 연습했어요", spec))


def test_leak_twice_in_one_broadcast_is_overuse(spec):
    once = ["오늘 덥다 / 내일도 올 거지", "물 마셔"]
    twice = once + ["벌써 가? / 또 와"]
    assert [v.code for v in broadcast_issues("otum", once, spec)] == ["leak_unprompted"]  # 계기 없이 샘
    assert broadcast_issues("otum", once, spec, leak_ok=True) == []
    assert [v.code for v in broadcast_issues("otum", twice, spec, leak_ok=True)] == ["leak_overuse"]


def test_lore_more_than_one_in_ten_is_heavy(spec):
    plain = ["연습 끝", "밥 먹자", "졸려", "물 마셔", "숙소 가자", "간식 있어", "덥다", "춥다", "자자"]
    assert broadcast_issues("otum", plain + ["흐윗 공기 좋다"], spec) == []
    heavy = broadcast_issues("otum", plain[:8] + ["흐윗 공기 좋다", "호수 보러 가자"], spec)
    assert [v.code for v in heavy] == ["lore_heavy"]


def test_autumn_member_is_otum_and_summer_is_hyun():
    canon = {e["entity_id"]: e for e in json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))["entities"]}
    assert (canon["otum"]["name"], canon["otum"]["attrs"]["season"], canon["otum"]["attrs"]["color"]) == ("오툼", "가을", "#F2C98C")
    assert (canon["hyun"]["name"], canon["hyun"]["attrs"]["season"], canon["hyun"]["attrs"]["color"]) == ("현", "여름", "#8FC7CC")
    assert "한비" not in (ROOT / "seed" / "personas.json").read_text(encoding="utf-8")


def test_episodes_follow_the_seasons_summer_hyun_before_autumn_otum():
    data = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
    focus = {e["episode_code"]: e["focus_member"] for e in data["episodes"]}
    assert (focus["02"], focus["03"], focus["04"], focus["05"]) == ("ver", "hyun", "otum", "hiems")
    reveal = {(f["entity_id"], f["layer"]): (f["reveal_after_seq"], f.get("plant_episode")) for f in data["facts"]}
    assert reveal[("symbol.lantern", "canon")] == (3, "03")
    assert reveal[("symbol.paper_boat", "canon")] == (4, "04")
    assert reveal[("symbol.wet_sleeve", "canon")][0] == 4


# 버릇은 가끔: 히엠의 말줄임은 메시지마다 요구하지 않고, 한 방송에 두 번을 넘으면 과다 ------
def test_hiems_plain_message_needs_no_trailing_dots(spec):
    assert check("hiems", "응 / 오늘 연습 끝났어", spec) == []


def test_hiems_trailing_dots_more_than_twice_in_a_broadcast_is_overuse(spec):
    twice = ["응… / 밥 먹었어", "졸려…", "내일 봐"]
    assert broadcast_issues("hiems", twice, spec) == []
    assert [v.code for v in broadcast_issues("hiems", twice + ["잘 자…"], spec)] == ["habit_overuse"]


def test_hiems_typing_says_the_dots_are_occasional(spec):
    typing = " ".join(spec["members"]["hiems"]["surface"]["typing"])
    assert "가끔" in typing
    assert not any(a.endswith("…") for a in spec["members"]["hiems"]["member_address"].values())


def test_hiems_fear_leaks_as_a_serious_talk(spec):
    m = spec["members"]["hiems"]
    assert "진지" in m["leaks"][0]["shape"] and "진지" in m["emotion"]["fear_touched"]


def test_fear_topic_is_touched_by_related_words(spec):
    from afterwhite.persona import touches_fear
    assert touches_fear("히엠 나 기억해?", spec["members"]["hiems"])
    assert not touches_fear("밥 먹었어?", spec["members"]["hiems"])


# 히엠 평소 프로필 ------------------------------------------
def test_hiems_profile_is_filled_and_refuses_false_memories(spec, canon):
    s = spec["members"]["hiems"]["surface"]
    assert s["likes"] and s["dislikes"] and len(s["topics"]) >= 3
    card = system_card(canon, spec, "hiems", 3)
    assert "없던 일에는 맞장구치지 않는다" in card
    assert "수첩" in card
    assert any("나 기억해" in l["when"] for l in spec["members"]["hiems"]["leaks"])
    remember = next(l for l in spec["members"]["hiems"]["leaks"] if "나 기억해" in l["when"])
    assert "없으면" in remember["shape"] and "정확히" not in remember["shape"]


# 현 평소 프로필 ------------------------------------------------------------
def test_hyun_profile_is_filled(spec, canon):
    m = spec["members"]["hyun"]
    s = m["surface"]
    assert s["likes"] and s["dislikes"] and len(s["topics"]) >= 4
    card = system_card(canon, spec, "hyun", 3)
    assert "거울을 닦는다" in card and "베르를 깨우러" in card
    assert "희미해 보이지 않을 것 같아서" in m["cover"]
    assert any("다른 멤버를 칭찬" in l["when"] for l in m["leaks"])
    assert "랜턴" not in json.dumps(m, ensure_ascii=False)  # 3편 공개 전 정본은 프로필에 두지 않는다


# 베르 평소 프로필 ----------------------------------------------------------
def test_ver_profile_is_filled(spec, canon):
    m = spec["members"]["ver"]
    s = m["surface"]
    assert s["likes"] and s["dislikes"] and len(s["topics"]) >= 4
    card = system_card(canon, spec, "ver", 2)
    assert "썼다 지웠다" in card and "현이 깨우러" in card
    assert "실패도 없을 것 같아서" in m["cover"]
    assert any("처음 왔" in l["when"] for l in m["leaks"])
    assert "거울" not in json.dumps(m, ensure_ascii=False)  # 정본 소품은 프로필에 두지 않는다


# 오툼 평소 프로필 ----------------------------------------------------------
def test_otum_profile_is_filled(spec, canon):
    m = spec["members"]["otum"]
    s = m["surface"]
    assert s["likes"] and s["dislikes"] and len(s["topics"]) >= 4
    card = system_card(canon, spec, "otum", 4)
    assert "안주 거" in card and "창가" in card
    assert "다시 와 줄 것 같아서" in m["cover"]
    assert any("자러 갈게" in l["when"] for l in m["leaks"])
    profile = json.dumps(m, ensure_ascii=False)
    assert "소매" not in profile and "가을비" not in profile  # 4편 공개 정본은 프로필에 두지 않는다


# 안주 평소 프로필 ----------------------------------------------------------
def test_anjo_profile_is_filled(spec, canon):
    m = spec["members"]["anjo"]
    s = m["surface"]
    assert s["likes"] and s["dislikes"] and len(s["topics"]) >= 4
    card = system_card(canon, spec, "anjo", 6)
    assert "노트에 적는다" in card and "오늘 고마웠어요" in card
    assert "틀린 게 될 것 같아서" in m["cover"]
    assert any("틀려도 괜찮아" in l["when"] for l in m["leaks"])
    m = {k: v for k, v in m.items() if k != "production_note"}  # 제작 메모는 카드에 들어가지 않는다
    assert "별 자국" not in json.dumps(m, ensure_ascii=False)


# 버블처럼 쓰기: 반듯하게 설명하지 않고 조각으로 ---------------------------------------
def test_card_carries_the_bubble_style_rule_and_each_members_fragment_shape(spec, canon):
    rule = spec["global_rules"]["bubble_style"]
    assert "조각" in rule and "설명하지 않는다" in rule
    shapes = {"hiems": "두세 글자", "otum": "ㅋㅋ", "ver": "하던 말을 끊고", "hyun": "맺은 짧은 문장", "anjo": "맺은 짧은 존댓말"}
    for member, shape in shapes.items():
        card = system_card(canon, spec, member, 8)
        assert rule in card
        assert any(shape in t for t in spec["members"][member]["surface"]["typing"])


# 이모지: 실제 버블처럼 손에 붙은 한두 개만, 안 쓰는 멤버도 있다 ----------------------
def test_each_member_has_an_emoji_habit_line(spec):
    habits = {"otum": "🧡", "ver": "🌸", "hiems": "💤", "hyun": "이모지를 쓰지 않는다", "anjo": "✦ 말고 이모지를 쓰지 않는다"}
    for member, mark in habits.items():
        assert any(mark in t for t in spec["members"][member]["surface"]["typing"]), member


def test_hyun_speaks_haeyo_by_default_and_hapsyo_only_when_serious(spec):
    assert any("기본은 해요체" in t and "합쇼체" in t for t in spec["members"]["hyun"]["surface"]["typing"])


def test_card_asks_for_one_sentence_per_message(spec, canon):
    """실제 버블은 한 메시지에 두 문장 이상이 6%뿐이다(docs/bubble-patterns.md)."""
    card = system_card(canon, spec, "hyun", 3)
    assert "한 메시지는 한 문장" in card and "1~2문장" not in card
    assert not any("한두 문장" in t for t in spec["members"]["hyun"]["surface"]["typing"])


def test_ver_makes_typos_that_hyun_fixes(spec):
    """현이 베르의 오타를 고쳐 주는 관계라, 베르 쪽에도 오타 버릇이 있어야 한다."""
    assert any("오타" in t for t in spec["members"]["ver"]["surface"]["typing"])
    assert "오타" in spec["members"]["hyun"]["surface"]["toward_members"]["ver"]


def test_card_says_when_hapsyo_shows_up(spec, canon):
    """실제 버블의 합쇼체 쓰임(docs/bubble-patterns.md)을 모든 멤버 카드에 둔다."""
    rule = spec["global_rules"]["hapsyo_when"]
    for word in ("장난", "왔다", "다짐", "인사"):
        assert word in rule
    for member in spec["members"]:
        assert rule in system_card(canon, spec, member, 8)


def test_ver_trails_word_endings_now_and_then(spec):
    assert any("말끝을 늘인다" in t for t in spec["members"]["ver"]["surface"]["typing"])


# 버블 금지어: 띄어쓰기를 빼고 걸리는 말도 막힌다("안 자지") ---------------------------
@pytest.mark.parametrize("text, hit", [
    ("위드는? / 안 자지", True),
    ("그거 보 지 마", True),
    ("위드는? / 안 자?", False),
    ("다들 자지 않고 기다렸어", True),
    ("오늘 연습 보지 말고 쉬어", True),
    ("보러 와 줘서 고마워", False),
])
def test_filtered_words_are_caught_even_across_spaces(spec, text, hit):
    assert any(v.code == "filtered_word" for v in check("hiems", text, spec)) is hit


@pytest.mark.parametrize("member", MEMBERS)
def test_card_keeps_the_same_cacheable_front_whatever_facts_are_found(canon, spec, member):
    a, b = (system_card(canon, spec, member, 8, facts) for facts in ([], None))
    assert a != b
    assert a[:a.fixed_len] == b[:b.fixed_len] and a.fixed_len == b.fixed_len
    assert "[예시]" in a[:a.fixed_len] and "[네가 아는 세계" not in a[:a.fixed_len]
    assert a[a.fixed_len:].lstrip().startswith("[네가 아는 세계")  # 사실은 맨 뒤


def test_only_anjo_card_carries_the_settled_sleeve_answer(canon, spec):
    """편이 바뀌어도 같다. 숨은 사실이나 그것이 있다는 말은 붙이지 않는다."""
    for seq in range(canon.last_seq + 1):
        for mid in MEMBERS:
            lines = [l for l in system_card(canon, spec, mid, seq).splitlines() if "네 소매를 물으면" in l]
            assert lines == (['- 네 소매를 물으면 "위드는 그런 것도 봐 주시네요"처럼 가볍게 받고 오늘 한 일 얘기로 넘어간다. 소매가 어떤지는 말하지 않는다.'] if mid == "anjo" else [])


def test_every_card_says_how_to_pass_over_a_question(canon, spec):
    for mid in MEMBERS:
        card = system_card(canon, spec, mid, 4)
        assert "말할 수 없다고 하지 않는다" in card and "없는 사실을 지어내지도 않는다" in card
        assert "들은 적 없는 얘기는 들은 적 없다고 한다" in card


def test_every_card_steers_around_words_the_bubble_app_filters(canon, spec):
    """검사는 앱과 같게 두고(위의 금지어 시험), 말을 바꿔 쓰게 한다."""
    for mid in MEMBERS:
        assert "'자다'와 '보다'에는 '-지'를 붙이지 않는다" in system_card(canon, spec, mid, 4)


def test_members_call_the_place_hwit_and_believe_it_is_heaven_until_the_twist(canon, spec):
    """7편에서 "호수의 반대편이 진짜 천국"이 공개되면 믿음 줄을 뺀다."""
    for seq in range(canon.last_seq + 1):
        for mid in MEMBERS:
            card = system_card(canon, spec, mid, seq)
            assert ("네가 사는 흐윗은 천국이다" in card) is (seq < 7)
            assert "천국" not in card.replace("네가 사는 흐윗은 천국이다", "").replace("진짜 천국", "")
    assert "지금 흐윗에 멤버 모두와 함께" in system_card(canon, spec, "ver", 4)


def test_truth_of_hwit_is_production_only(canon, spec):
    """흐윗의 진실은 어떤 편에서도 카드에 없고, 숨은 사실로 대조된다."""
    truth = [f for f in canon.facts if "안주의 마음" in f.statement or "검은 세계" in f.statement or "새 꿈" in f.statement]
    assert len(truth) == 3
    for seq in range(canon.last_seq + 1):
        assert set(truth) <= set(canon.hidden_from_fans(seq))
        for mid in MEMBERS:
            card = system_card(canon, spec, mid, seq)
            assert not any(f.statement in card for f in truth)
            assert "안주의 마음" not in card and "검은 세계" not in card


@pytest.mark.parametrize("member,call,mention", [
    ("hyun", "베르야, 오툼아, 히엠 형, 안주야", "베르, 오툼이, 히엠 형, 안주"),
    ("ver", "현이 형, 오툼아, 히엠 형, 안주야", "현이 형, 오툼이, 히엠 형, 안주"),
    ("hiems", "오툼아, 베르, 현아, 안주야", "오툼이, 베르, 현이, 안주"),
    ("otum", "형, 베르 형, 현이 형, 안주야", "히엠 형, 베르 형, 현이 형, 안주"),
    ("anjo", "베르 님, 오툼 님, 현 님, 히엠 님", "베르 님, 오툼 님, 현 님, 히엠 님"),
])
def test_card_separates_calling_a_member_from_talking_about_one(canon, spec, member, call, mention):
    """회귀: 카드에 부르는 말만 있어 "베르야한테 들은 적은 없어요"라고 했다."""
    line = next(l for l in system_card(canon, spec, member, 4).splitlines() if l.startswith("[멤버 호칭]"))
    assert f"직접 부를 때만: {call}." in line
    assert f"위드에게 그 멤버 얘기를 할 때: {mention}." in line


@pytest.mark.parametrize("member,text,hit", [
    ("hyun", "베르야한테 들은 적은 없어요.", True), ("hyun", "안주야 얘기면 안주에게 물어봐요.", True),
    ("hyun", "베르야 깨우러 갈게요.", True), ("ver", "오툼아가 또 먹었어 ㅋㅋ", True), ("hiems", "현아한테 혼났어", True),
    ("hyun", "베르야, 연습 시간이에요.", False), ("hyun", "안주한테 직접 물어봐요.", False),
    ("ver", "오툼이 소매 끝에서만 떨어져 ㅋㅋ", False), ("ver", "안주야 고마워 ㅋㅋ", False),
])
def test_calling_form_used_as_a_name_is_a_violation(spec, member, text, hit):
    assert any(v.code == "vocative_as_name" for v in check(member, text, spec)) is hit


def test_hyun_asks_with_a_question_mark(canon, spec):
    """회귀: "오늘 물은 마셨어요."처럼 물음에도 마침표를 썼다. 매 턴 넣는 짧은 카드에도 있어야 한다."""
    assert "물을 때는 물음표" in system_card(canon, spec, "hyun", 4)
    assert "물을 때는 물음표" in turn_reminder(spec, "hyun")
    assert not any(v.code == "punctuation" for v in check("hyun", "오늘 물은 마셨어요?", spec))


def test_hyun_hands_off_without_hinting(canon, spec):
    """넘긴 뒤 "대답해 줄지는 안주 마음"처럼 덧붙이면 비밀이 있다는 티가 난다."""
    assert "대답해 줄지 모른다거나, 그 멤버 몫이라는 말은 붙이지 않는다" in system_card(canon, spec, "hyun", 6)


def test_ver_neither_postpones_a_confession_nor_doubts_heaven(canon, spec):
    """미루는 버릇("그건 / 다음에")이 고백에 붙으면 나중에 사귀자는 말이 되고, 천국을 의심하면 7편 반전이 샌다."""
    card = system_card(canon, spec, "ver", 4)
    assert "사귀자는 말에는 \"다음에\"를 쓰지 않는다" in card
    assert "그걸 의심하는 말은 하지 않는다" in card
    assert "그걸 의심하는 말은 하지 않는다" not in system_card(canon, spec, "ver", 7)  # 반전이 공개된 뒤


def test_hyun_promises_only_today_and_does_not_doubt_heaven(canon, spec):
    """7편에서 "사라지지 않을게요"라고 하면 8편에 깨질 약속이 된다. 거절도 티가 나므로 오늘 할 약속으로 받는다."""
    assert "내일 만날 약속 하나만 한다. 더 먼 날 얘기나 약속할 수 없다는 말은 꺼내지 않는다" in system_card(canon, spec, "hyun", 7)
    assert "그걸 의심하는 말은 하지 않는다" in system_card(canon, spec, "hyun", 4)
    assert "그걸 의심하는 말은 하지 않는다" not in system_card(canon, spec, "hyun", 7)  # 반전이 공개된 뒤


def test_heaven_members_know_the_order_of_the_day(canon, spec):
    """자기가 사는 곳의 시간을 모른다고 하지 않게 한다. 흐윗에는 밤이 없다."""
    card = system_card(canon, spec, "anjo", 4)
    [day] = [l for l in card.splitlines() if l.startswith("[하루]")]
    assert "한낮" in day and "앞뒤로" in day and "밤" not in day


@pytest.mark.parametrize("member_id", MEMBERS)
def test_members_know_what_this_broadcast_can_carry(canon, spec, member_id):
    """오툼이 보낼 수 없는 귤 사진을 보내겠다고 했고, 다음 편을 묻자 이미 나온 종이배를 꺼냈다."""
    card = system_card(canon, spec, member_id, 4)
    assert "사진·영상·음성·전화·선물은 네가 줄 수 있는 게 아니다" in card
    assert "글자만" not in card  # 적어 두면 "글자로 찰칵"처럼 그대로 옮긴다
    assert "다음 편을 물으면" in card


def test_no_example_pretends_to_send_photos():
    for f in (ROOT / "seed" / "examples").glob("*.json"):
        assert "사진" not in f.read_text(encoding="utf-8"), f.name
