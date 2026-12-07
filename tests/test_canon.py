from pathlib import Path

from afterwhite.canon import Audience, Canon

SEED = Path(__file__).resolve().parents[1] / "seed" / "canon.json"


def test_seed_is_valid():
    Canon.load(SEED)


def test_fans_see_nothing_before_release():
    canon = Canon.load(SEED)
    assert canon.visible_facts(Audience.FAN, published_seq=0) == []


def test_lake_secret_hidden_until_episode_7():
    canon = Canon.load(SEED)
    secret = "거울 조각은 호수의 빈 틈과 모양이 꼭 맞는 호수의 조각이다."
    seen_at_6 = [f.statement for f in canon.visible_facts(Audience.FAN, 6)]
    seen_at_7 = [f.statement for f in canon.visible_facts(Audience.FAN, 7)]
    assert secret not in seen_at_6
    assert secret in seen_at_7


def test_star_marks_meaning_never_leaks_to_fans_in_stage_1():
    canon = Canon.load(SEED)
    fan_text = " ".join(f.statement for f in canon.visible_facts(Audience.FAN, 8))
    assert "별 자국" not in fan_text
    assert "밤하늘이 된다" not in fan_text


def test_production_sees_everything():
    canon = Canon.load(SEED)
    assert len(canon.visible_facts(Audience.PRODUCTION, 0)) == len(canon.facts)
