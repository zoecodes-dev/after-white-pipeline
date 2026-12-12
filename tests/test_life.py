from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from afterwhite.life import BANDS, current_band, time_label

KST = ZoneInfo("Asia/Seoul")


def at(h, m=0):
    return datetime(2026, 12, 12, h, m, tzinfo=KST)


@pytest.mark.parametrize("h,m,owner", [
    (5, 59, "hiems"), (6, 0, "ver"), (10, 59, "ver"), (11, 0, "hyun"),
    (16, 0, "hanbi"), (20, 59, "hanbi"), (21, 0, "hiems"), (0, 0, "hiems"),
])
def test_band_boundaries_in_kst(h, m, owner):
    assert current_band(at(h, m)).owner == owner


def test_utc_input_is_converted_to_kst():
    # UTC 00:00 = KST 09:00
    assert current_band(datetime(2026, 12, 12, 0, 0, tzinfo=timezone.utc)).owner == "ver"


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        current_band(datetime(2026, 12, 12, 9, 0))


def test_anjo_has_no_time():
    assert len(BANDS) == 4
    assert all(b.owner != "anjo" for b in BANDS)


def test_labels_and_colors():
    b = current_band(at(22))
    assert (b.label, b.color, b.time_tag) == ("히엠의 시간", "#CBD6E6", "rest")
    assert current_band(at(7)).label == "베르의 시간"


def test_human_world_uses_real_time_of_day():
    assert time_label("place.human_world", at(22)) == "밤"
    assert time_label("place.human_world", at(7)) == "아침"
    assert time_label("place.heaven", at(22)) == "히엠의 시간"


# 하루 일정·사건 ----------------------------------------------------------------
import random  # noqa: E402
from datetime import date, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

from afterwhite.life import load_life, plan_day, schedule_for  # noqa: E402
from afterwhite.persona import load_spec  # noqa: E402
from afterwhite.world import WorldState  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = load_spec(ROOT / "seed" / "personas.json")
DAY = date(2026, 12, 12)


def ev(i, participants, place="place.heaven", reveal=0, cooldown=3):
    return {"id": f"e{i}", "summary": f"사건 {i}", "participants": participants,
            "perspectives": {p: "힌트" for p in participants}, "band": None, "place": place,
            "cooldown_days": cooldown, "reveal_after_seq": reveal}


def test_seed_life_loads():
    schedule, events = load_life(ROOT / "seed" / "life")
    assert set(schedule["heaven"]) == {"spring", "summer", "autumn", "winter"}
    assert events and all({"id", "participants", "place", "cooldown_days"} <= set(e) for e in events)


def test_schedule_for_band():
    schedule, _ = load_life(ROOT / "seed" / "life")
    assert schedule_for(schedule, "place.heaven", current_band(at(12))) == schedule["heaven"]["summer"]


def test_cooldown_blocks_recent_events():
    world = WorldState.initial(SPEC, 3)
    events = [ev(1, ["ver", "hyun"]), ev(2, ["hanbi"])]
    got = plan_day(events, world, DAY, 3, {"e1": DAY - timedelta(days=1)}, random.Random(0), n=3)
    assert [e.event_id for e in got] == ["e2"]


def test_hidden_and_future_events_not_planned():
    world = WorldState.initial(SPEC, 3)
    events = [ev(1, ["ver"], reveal=None), ev(2, ["ver"], reveal=5), ev(3, ["ver"])]
    got = plan_day(events, world, DAY, 3, {}, random.Random(0), n=3)
    assert [e.event_id for e in got] == ["e3"]


def test_after_08_heaven_events_only_with_anjo():
    world = WorldState.initial(SPEC, 8)
    events = [ev(1, ["hanbi", "anjo"]), ev(2, ["anjo"]), ev(3, ["hanbi", "hyun"], place="place.human_world")]
    got = plan_day(events, world, DAY, 8, {}, random.Random(0), n=3)
    assert sorted(e.event_id for e in got) == ["e2", "e3"]
    assert all(world.check_event_consistency(e) == [] for e in got)


def test_no_night_in_heaven():
    world = WorldState.initial(SPEC, 3)
    assert world.time_of_day != "밤"
    assert world.time_of("hanbi", at(22)) == "히엠의 시간"
    after = WorldState.initial(SPEC, 8)
    assert after.time_of("hanbi", at(22)) == "밤"
    assert after.time_of("anjo", at(22)) == "히엠의 시간"


def test_today_is_planned_once_per_day_and_respects_cooldown():
    from afterwhite.life import make_today
    events = [ev(1, ["ver"], cooldown=2), ev(2, ["hanbi"], cooldown=2)]
    clock = {"now": at(9)}
    today = make_today(events, SPEC, 3, lambda: clock["now"], rng=random.Random(0), n=1)
    first = today()
    assert today() is first                      # 같은 날은 다시 뽑지 않는다
    clock["now"] = at(9) + timedelta(days=1)
    second = today()
    assert second[0].event_id != first[0].event_id  # 어제 것은 쿨다운


def test_noon_is_hyun_summer_and_evening_is_autumn_otum():
    """현은 여름(한낮 햇살), 오툼(hanbi)은 가을(해 질 녘). 색도 계절을 따라간다."""
    noon, dusk = current_band(at(12)), current_band(at(17))
    assert (noon.key, noon.owner, noon.label, noon.color) == ("summer", "hyun", "현의 시간", "#8FC7CC")
    assert (dusk.key, dusk.owner, dusk.label, dusk.color) == ("autumn", "hanbi", "오툼의 시간", "#F2C98C")


def test_episode_focus_member_is_open_for_three_days_after_release():
    from afterwhite.life import open_members
    eps = [{"seq": 5, "focus_member": "hiems"}, {"seq": 7, "focus_member": None}]
    released = at(9).date() - timedelta(days=2)
    assert open_members(eps, 5, released, at(9)) == {"hiems"}
    assert open_members(eps, 5, released, at(9) + timedelta(days=1)) == set()  # 사흘 지남
    assert open_members(eps, 7, released, at(9)) == set()  # 주인공 없는 편
    assert open_members(eps, 5, None, at(9)) == set()      # 공개 날짜를 모르면 없음
