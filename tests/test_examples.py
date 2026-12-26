import json
import random
from pathlib import Path

import pytest

from afterwhite.examples import Example, load_bank, speakable, validate_bank

ROOT = Path(__file__).resolve().parents[1]
BANK_DIR = ROOT / "seed" / "examples"
MEMBERS = ["ver", "otum", "hyun", "hiems", "anjo"]


def ex(i, member="otum", layer="surface", reveal=0, **tags):
    t = {"time": "midday", "event": "idle", "fan_reply": "none", "layer": layer} | tags
    return {"id": f"{member}-{i:04d}", "text": f"새로 쓴 예시 {i}", "tags": t, "reveal_after_seq": reveal}


def write_bank(tmp_path, items, member="otum"):
    (tmp_path / f"{member}.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return tmp_path


# 형식 ------------------------------------------------------------------------
def test_seed_bank_loads_and_validates():
    bank = load_bank(BANK_DIR)
    validate_bank(bank)
    assert set(MEMBERS) <= set(bank)
    assert all(isinstance(e, Example) for es in bank.values() for e in es)


def test_unknown_tag_value_is_rejected(tmp_path):
    bank = load_bank(write_bank(tmp_path, [ex(1, event="spaceship")]))
    with pytest.raises(ValueError, match="spaceship"):
        validate_bank(bank)


def test_duplicate_id_is_rejected(tmp_path):
    bank = load_bank(write_bank(tmp_path, [ex(1), ex(1)]))
    with pytest.raises(ValueError, match="중복"):
        validate_bank(bank)


def test_missing_layer_is_rejected(tmp_path):
    item = ex(1)
    del item["tags"]["layer"]
    with pytest.raises(ValueError, match="layer"):
        validate_bank(load_bank(write_bank(tmp_path, [item])))


def test_joint_needs_two_members(tmp_path):
    item = ex(1, member="joint") | {"with": ["otum"]}
    with pytest.raises(ValueError, match="두 명"):
        validate_bank(load_bank(write_bank(tmp_path, [item], member="joint")))


def test_speakable_drops_hidden_and_future(tmp_path):
    bank = load_bank(write_bank(tmp_path, [ex(1, reveal=0), ex(2, reveal=5), ex(3, reveal=None)]))
    assert [e.id for e in speakable(bank["otum"], published_seq=3)] == ["otum-0001"]
    assert [e.id for e in speakable(bank["otum"], published_seq=5)] == ["otum-0001", "otum-0002"]


# 고르기 ----------------------------------------------------------------------
from afterwhite.examples import Situation, select_examples  # noqa: E402


@pytest.fixture
def bank20(tmp_path):
    items = [ex(i, event=("meal" if i <= 10 else "practice"), time=("midday" if i % 2 else "rest")) for i in range(1, 17)]
    items += [ex(17, layer="leak", event="meal"), ex(18, layer="leak", event="meal"),
              ex(19, layer="cover", event="meal", fan_reply="worry"), ex(20, reveal=None, event="meal")]
    return load_bank(write_bank(tmp_path, items))


MEAL = Situation(time="midday", event="meal", fan_reply="none")


def ids(es):
    return [e.id for e in es]


def test_best_matching_tags_come_first(bank20):
    got = select_examples(bank20, "otum", MEAL, published_seq=1, recent=[], k=2, rng=random.Random(0))
    assert all(e.tags["event"] == "meal" and e.tags["time"] == "midday" for e in got)


def test_leak_only_when_allowed(bank20):
    no = select_examples(bank20, "otum", MEAL, 1, [], k=10, rng=random.Random(0))
    assert all(e.tags["layer"] != "leak" for e in no)
    yes = select_examples(bank20, "otum", Situation("midday", "meal", "none", leak_ok=True), 1, [], k=19, rng=random.Random(0))
    assert any(e.tags["layer"] == "leak" for e in yes)


def test_hidden_examples_never_selected(bank20):
    got = select_examples(bank20, "otum", MEAL, 99, [], k=19, rng=random.Random(0))
    assert "otum-0020" not in ids(got)


def test_recent_are_skipped_when_enough_left(bank20):
    recent = ["otum-0001", "otum-0003"]
    got = select_examples(bank20, "otum", MEAL, 1, recent, k=4, rng=random.Random(0))
    assert not set(recent) & set(ids(got))


def test_oldest_recent_comes_back_first_when_short(tmp_path):
    bank = load_bank(write_bank(tmp_path, [ex(i) for i in range(1, 4)]))
    # 앞이 가장 최근: 0003이 제일 오래전에 씀
    got = select_examples(bank, "otum", MEAL, 1, ["otum-0001", "otum-0002", "otum-0003"], k=1, rng=random.Random(0))
    assert ids(got) == ["otum-0003"]


def test_no_matching_tags_still_returns_k(bank20):
    got = select_examples(bank20, "otum", Situation("morning", "stage", "praise"), 1, [], k=6, rng=random.Random(0))
    assert len(got) == 6
    assert all(e.tags["layer"] == "surface" for e in got)


def test_one_event_does_not_take_over(bank20):
    got = select_examples(bank20, "otum", MEAL, 1, [], k=6, rng=random.Random(0))
    assert max(sum(e.tags["event"] == ev for e in got) for ev in {"meal", "practice"}) <= 3


def test_same_seed_same_result(bank20):
    a = select_examples(bank20, "otum", MEAL, 1, [], k=5, rng=random.Random(7))
    b = select_examples(bank20, "otum", MEAL, 1, [], k=5, rng=random.Random(7))
    assert ids(a) == ids(b)


# 반복·복붙 --------------------------------------------------------------------
from afterwhite.examples import repetition_issues, similarity  # noqa: E402


def test_similarity_bounds():
    assert similarity("오늘 연습 끝나고 떡볶이 먹었어", "오늘 연습 끝나고 떡볶이 먹었어") == 1.0
    assert similarity("오늘 연습 끝나고 떡볶이 먹었어", "거기 바람 많이 불어?") < 0.2


def test_copying_an_example_is_flagged():
    got = repetition_issues("오늘 연습 끝나고 떡볶이 먹었어!! / 배불러", [], ["오늘 연습 끝나고 떡볶이 먹었어"])
    assert got == ["copy"]


def test_repeating_recent_message_is_flagged():
    got = repetition_issues("숙소 가는 길에 하늘이 너무 예뻤다", ["숙소 가는 길에 하늘이 진짜 너무 예뻤다"], [])
    assert got == ["repeat"]


def test_short_messages_are_ignored():
    assert repetition_issues("응 / ㅋㅋㅋ / 헐", ["응 / ㅋㅋㅋ / 헐"], ["ㅋㅋㅋ"]) == []


def test_fresh_text_is_fine():
    assert repetition_issues("새 운동화 신고 연습실 갔다", ["어제는 늦잠 잤어"], ["밥 먹었어?"]) == []


def test_every_member_has_enough_everyday_examples():
    """한두 개뿐이면 매번 같은 예시가 들어가 그 말만 되풀이한다."""
    bank = load_bank(BANK_DIR)
    for member in MEMBERS:
        assert sum(e.tags["layer"] == "surface" for e in speakable(bank[member], 0)) >= 12, member
