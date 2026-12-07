"""세계 상태: 다섯 멤버가 함께 읽고 쓰는 공유 기억.

멤버들이 같은 시간, 같은 장소에 산다는 느낌을 만들고,
멤버 사이의 모순(한 명이 동시에 두 곳, 서로 다른 말)을 막는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field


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
    def initial(cls, spec: dict, published_seq: int, time_of_day: str = "밤",
                weather: dict[str, str] | None = None) -> "WorldState":
        locations = resolve_locations(spec, published_seq)
        return cls(
            published_seq=published_seq,
            time_of_day=time_of_day,
            weather=weather or {"place.heaven": "맑음(천국에는 날씨가 없다)", "place.human_world": "비"},
            members={m: MemberState(location=loc) for m, loc in locations.items()},
        )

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


def resolve_locations(spec: dict, published_seq: int) -> dict[str, str]:
    loc = spec["locations"]
    current = {m: loc["default"] for m in spec["members"]}
    for seq_str, mapping in sorted(loc["after_seq"].items(), key=lambda kv: int(kv[0])):
        if published_seq >= int(seq_str):
            current.update(mapping)
    return current
