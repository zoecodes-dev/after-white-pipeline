"""세계 상태: 다섯 멤버가 함께 읽고 쓰는 공유 기억.

멤버들이 같은 시간, 같은 장소에 산다는 느낌을 만들고,
멤버 사이의 모순(한 명이 동시에 두 곳, 서로 다른 말)을 막는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime

from .life import time_label


@dataclass
class MemberState:
    location: str
    awake: bool = True
    doing: str = ""


@dataclass(frozen=True)
class Claim:
    """방송 속 문장에서 뽑은 구조화된 주장. 예: 한비가 '히엠 형 자'라고 말함."""
    speaker: str
    subject: str
    attr: str      # 'awake' | 'location' | 'doing'
    value: object


@dataclass
class MemberEvent:
    event_id: str
    summary: str
    participants: list[str]
    perspectives: dict[str, str] = field(default_factory=dict)  # member_id → 그 멤버가 전한 말
    reveal_after_seq: int | None = 0


@dataclass
class WorldState:
    published_seq: int
    time_of_day: str
    weather: dict[str, str]               # location → 날씨
    members: dict[str, MemberState]
    events: list[MemberEvent] = field(default_factory=list)

    @classmethod
    def initial(cls, spec: dict, published_seq: int, time_of_day: str = "",
                weather: dict[str, str] | None = None) -> "WorldState":
        locations = resolve_locations(spec, published_seq)
        return cls(
            published_seq=published_seq,
            time_of_day=time_of_day,
            weather=weather or {"place.heaven": "맑음(천국에는 날씨가 없다)", "place.human_world": "비"},
            members={m: MemberState(location=loc) for m, loc in locations.items()},
        )

    def time_of(self, member_id: str, now: datetime) -> str:
        """천국에는 밤이 없다: 천국 멤버는 멤버의 시간, 인간 세계 멤버는 실제 시간대."""
        return time_label(self.members[member_id].location, now)

    # 모순 검사 -----------------------------------------------------------
    def check_broadcast(self, member_id: str) -> list[str]:
        st = self.members[member_id]
        return [] if st.awake else [f"{member_id}는 자는 중인데 방송함"]

    def check_claim(self, claim: Claim) -> list[str]:
        actual = getattr(self.members[claim.subject], claim.attr)
        if actual != claim.value:
            return [f"{claim.speaker}의 말({claim.subject}.{claim.attr}={claim.value})이 세계 상태({actual})와 다름"]
        return []

    def can_interject(self, from_member: str, into_member: str) -> bool:
        """다른 멤버 방송에 끼어들 수 있나. 같은 장소에 있어야 한다."""
        return self.members[from_member].location == self.members[into_member].location

    def can_hear(self, listener: str, speaker: str) -> bool:
        """08 이후: 천국의 안주는 넷의 방송을 볼 수 있지만, 넷은 안주의 말을 듣지 못한다."""
        if self.members[listener].location == self.members[speaker].location:
            return True
        return self.members[listener].location == "place.heaven"

    def weather_at(self, member_id: str) -> str:
        return self.weather[self.members[member_id].location]

    def record(self, event: MemberEvent) -> None:
        self.events.append(event)

    def check_event_consistency(self, event: MemberEvent) -> list[str]:
        problems = []
        locs = {self.members[p].location for p in event.participants}
        if len(locs) > 1:
            problems.append(f"다른 장소에 있는 멤버들이 같은 사건에 참여: {event.summary}")
        for teller in event.perspectives:
            if teller not in self.members:
                problems.append(f"알 수 없는 멤버: {teller}")
            elif not self.can_hear(teller, event.participants[0]) and teller not in event.participants:
                problems.append(f"{teller}는 이 사건을 알 수 없음: {event.summary}")
        return problems


# 저장 (conn은 psycopg AsyncConnection) -----------------------------------------
async def init_world(conn, spec: dict, published_seq: int) -> None:
    """비어 있는 행만 초기값으로 채운다. 두 번 불러도 같다."""
    world = WorldState.initial(spec, published_seq)
    await conn.execute(
        "INSERT INTO world_clock (time_of_day, weather) VALUES (%s, %s::jsonb) ON CONFLICT (id) DO NOTHING",
        (world.time_of_day, json.dumps(world.weather, ensure_ascii=False)))
    for member_id, state in world.members.items():
        await conn.execute(
            "INSERT INTO member_state (member_id, location) VALUES (%s, %s) ON CONFLICT (member_id) DO NOTHING",
            (member_id, state.location))


async def load_world(conn, spec: dict, published_seq: int) -> WorldState:
    """위치는 저장값을 읽지 않고 공개 시점으로 계산한다. 멤버에게서 읽는 것은 awake, doing뿐이다."""
    clock = await (await conn.execute("SELECT time_of_day, weather FROM world_clock")).fetchone()
    world = WorldState.initial(spec, published_seq, *(clock or ()))
    cursor = await conn.execute("SELECT member_id, awake, doing FROM member_state")
    for member_id, awake, doing in await cursor.fetchall():
        state = world.members[member_id]
        state.awake, state.doing = awake, doing
    return world


async def apply_claim(conn, spec: dict, published_seq: int, claim: Claim) -> bool:
    """자기 awake·doing은 갱신한다. 그 밖의 어긋난 말은 덮어쓰지 않고 모순으로 남긴다(남기면 True)."""
    if claim.subject not in spec["members"] or claim.attr not in ("awake", "location", "doing"):
        raise ValueError(f"알 수 없는 주장: {claim.subject}.{claim.attr}")
    world = await load_world(conn, spec, published_seq)
    if claim.speaker == claim.subject and claim.attr != "location":
        # attr은 위에서 걸렀으므로 열 이름으로 써도 된다
        await conn.execute(
            f"INSERT INTO member_state (member_id, location, {claim.attr}) VALUES (%s, %s, %s) "
            f"ON CONFLICT (member_id) DO UPDATE SET {claim.attr} = EXCLUDED.{claim.attr}, updated_at = now()",
            (claim.subject, world.members[claim.subject].location, claim.value))
        return False
    actual = getattr(world.members[claim.subject], claim.attr)
    # doing이 빈 값이면 "모름"이라 어긋날 수 없다.
    # ponytail: 문자열이 같은지만 본다. 같은 뜻의 다른 표현도 모순이 된다. 잦으면 판정 모델로 바꾼다.
    if actual == "" or not world.check_claim(claim):
        return False
    await conn.execute(
        "INSERT INTO world_contradictions (speaker, subject, attr, claimed, actual) VALUES (%s, %s, %s, %s, %s)",
        (claim.speaker, claim.subject, claim.attr, str(claim.value), str(actual)))
    return True


def resolve_locations(spec: dict, published_seq: int) -> dict[str, str]:
    loc = spec["locations"]
    current = {m: loc["default"] for m in spec["members"]}
    for seq_str, mapping in sorted(loc["after_seq"].items(), key=lambda kv: int(kv[0])):
        if published_seq >= int(seq_str):
            current.update(mapping)
    return current
