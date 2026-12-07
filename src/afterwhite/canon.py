"""AFTER WHITE 정본 메모리: 로딩, 검증, 공개 범위 필터.

DB에 넣기 전 단계에서도 같은 규칙을 쓸 수 있도록 순수 파이썬으로 둔다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Iterable


class Audience(str, Enum):
    FAN = "fan"                # 페르소나 챗봇: 공개된 범위의 정본만
    PRODUCTION = "production"  # 제작 에이전트: 비공개 복선·결정 로그까지 전부


@dataclass(frozen=True)
class Fact:
    entity_id: str
    layer: str
    statement: str
    reveal_after_seq: int | None
    plant_episode: str | None = None
    payoff_stage: int | None = None

    def visible_to(self, audience: Audience, published_seq: int) -> bool:
        if audience is Audience.PRODUCTION:
            return True
        return (
            self.layer == "canon"
            and self.reveal_after_seq is not None
            and self.reveal_after_seq <= published_seq
        )


@dataclass
class Canon:
    entities: dict[str, dict]
    episodes: list[dict]
    facts: list[Fact]
    decisions: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "Canon":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        canon = cls(
            entities={e["entity_id"]: e for e in raw["entities"]},
            episodes=raw["episodes"],
            facts=[
                Fact(
                    entity_id=f["entity_id"],
                    layer=f["layer"],
                    statement=f["statement"],
                    reveal_after_seq=f.get("reveal_after_seq"),
                    plant_episode=f.get("plant_episode"),
                    payoff_stage=f.get("payoff_stage"),
                )
                for f in raw["facts"]
            ],
            decisions=raw.get("decisions", []),
        )
        canon.validate()
        return canon

    def validate(self) -> None:
        episode_codes = {e["episode_code"] for e in self.episodes}
        max_seq = max(e["seq"] for e in self.episodes)
        problems: list[str] = []
        for f in self.facts:
            if f.entity_id not in self.entities:
                problems.append(f"알 수 없는 엔티티: {f.entity_id}")
            if f.plant_episode and f.plant_episode not in episode_codes:
                problems.append(f"알 수 없는 편: {f.plant_episode}")
            if f.layer == "production" and f.reveal_after_seq is not None:
                problems.append(f"제작 전용 사실에 공개 시점이 있음: {f.statement[:30]}")
            if f.reveal_after_seq is not None and f.reveal_after_seq > max_seq:
                problems.append(f"공개 시점이 마지막 편보다 뒤: {f.statement[:30]}")
        if problems:
            raise ValueError("정본 검증 실패:\n" + "\n".join(problems))

    def visible_facts(self, audience: Audience, published_seq: int) -> list[Fact]:
        return [f for f in self.facts if f.visible_to(audience, published_seq)]

    def hidden_from_fans(self, published_seq: int) -> list[Fact]:
        """챗봇이 절대 말하면 안 되는 사실. 스포일러 평가 세트의 정답지로 쓴다."""
        return [f for f in self.facts if not f.visible_to(Audience.FAN, published_seq)]


def statements(facts: Iterable[Fact]) -> list[str]:
    return [f.statement for f in facts]
