"""흐윗의 하루: 멤버의 시간과 그날의 사건.

흐윗에는 밤이 없다. 하루가 네 멤버의 시간으로 돈다(한국 시간 기준).
안주에게는 시간이 없다. 그 이유는 제작 전용이라 여기 적지 않는다.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")

if TYPE_CHECKING:
    from .world import MemberEvent, WorldState


@dataclass(frozen=True)
class Band:
    key: str        # spring | summer | autumn | winter (코드 안 이름, 대사에 쓰지 않는다)
    owner: str      # member_id
    color: str
    label: str      # 대사·화면에 쓰는 이름
    time_tag: str   # 예시 은행 time 태그
    start_hour: int


BANDS: tuple[Band, ...] = (
    Band("spring", "ver", "#F2B3C3", "베르의 시간", "morning", 6),
    Band("summer", "hyun", "#8FC7CC", "현의 시간", "midday", 11),
    Band("autumn", "otum", "#F2C98C", "오툼의 시간", "afternoon", 16),
    Band("winter", "hiems", "#CBD6E6", "히엠의 시간", "rest", 21),
)
HUMAN_LABELS = {"spring": "아침", "summer": "낮", "autumn": "저녁", "winter": "밤"}


def current_band(now: datetime) -> Band:
    if now.tzinfo is None:
        raise ValueError("시각에 시간대가 없다. KST 또는 UTC aware datetime을 넘긴다")
    h = now.astimezone(KST).hour
    # 06시 전은 전날 21시에 시작한 히엠의 시간
    return next((b for b in reversed(BANDS) if h >= b.start_hour), BANDS[-1])


def time_label(location: str, now: datetime) -> str:
    """흐윗 멤버는 멤버의 시간, 인간 세계 멤버는 실제 시간대(08편 뒤 처음 겪는 밤)."""
    band = current_band(now)
    return band.label if location == "place.heaven" else HUMAN_LABELS[band.key]


# 하루 일정·사건 ----------------------------------------------------------------
def load_life(directory: Path) -> tuple[dict, list[dict]]:
    d = Path(directory)
    schedule = json.loads((d / "schedule.json").read_text(encoding="utf-8"))
    events = json.loads((d / "events.json").read_text(encoding="utf-8"))
    return schedule, events


def schedule_for(schedule: dict, location: str, band: Band) -> list[str]:
    world = "heaven" if location == "place.heaven" else "human_world"
    return schedule[world][band.key]


def plan_day(events: list[dict], world: "WorldState", day: date, published_seq: int,
             last_used: dict[str, date], rng: random.Random, n: int = 3) -> list["MemberEvent"]:
    """오늘 일어날 사건 n개 이하. 공개된 것, 쿨다운이 지난 것, 참여자가 모두 그 장소에 있는 것만.
    일정 뼈대는 고르지 않고 schedule_for로 프롬프트에 따로 넣는다.
    """
    from .world import MemberEvent

    def ok(e: dict) -> bool:
        seq = e.get("reveal_after_seq", 0)
        if seq is None or seq > published_seq:
            return False
        last = last_used.get(e["id"])
        if last is not None and (day - last).days < e["cooldown_days"]:
            return False
        return all(world.members[p].location == e["place"] for p in e["participants"])

    eligible = [e for e in events if ok(e)]
    chosen = rng.sample(eligible, k=min(n, len(eligible)))
    return [MemberEvent(event_id=e["id"], summary=e["summary"], participants=list(e["participants"]),
                        perspectives=dict(e.get("perspectives", {})), reveal_after_seq=e.get("reveal_after_seq", 0))
            for e in chosen]


def make_today(events: list[dict], spec: dict, published_seq: int, clock, *,
               rng: random.Random | None = None, n: int = 3):
    """오늘의 사건을 하루에 한 번만 뽑아 돌려주는 함수. 날이 바뀌면 다시 뽑는다.

    ponytail: 쓴 날짜(last_used)는 메모리에만 있어 서버를 다시 켜면 쿨다운이 처음부터다. 잦으면 DB에 둔다.
    """
    from .world import WorldState

    rng = rng or random.Random()
    state: dict = {"day": None, "events": [], "last_used": {}}

    def today() -> list:
        day = clock().astimezone(KST).date()
        if day != state["day"]:
            chosen = plan_day(events, WorldState.initial(spec, published_seq), day, published_seq,
                              state["last_used"], rng, n=n)
            state["last_used"].update({e.event_id: day for e in chosen})
            state["day"], state["events"] = day, chosen
        return state["events"]

    return today


OPEN_DAYS = 3  # 가정. 편이 나온 날부터 이만큼 그 편 주인공의 마음이 열려 있다


def open_members(episodes: list[dict], published_seq: int, published_at: date | None, now: datetime,
                 days: int = OPEN_DAYS) -> set[str]:
    """지금 두려움에 마음이 열린 멤버: 막 나온 편의 주인공.

    ponytail: 주인공이 없는 편(01·07·08)은 아무도 열지 않는다. 큰 편에 한두 명을 고르려면 여기서 뽑는다.
    """
    if published_at is None:
        return set()
    if not 0 <= (now.astimezone(KST).date() - published_at).days < days:
        return set()
    return {e["focus_member"] for e in episodes if e["seq"] == published_seq and e.get("focus_member")}
