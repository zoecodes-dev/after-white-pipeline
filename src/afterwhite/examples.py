"""멤버별 예시 은행: 적재·검증·고르기·반복 검사.

예시는 모두 새로 쓴 문장이다. 실제 아이돌 문장은 넣지 않는다(원문 대조: scripts/check_against_raw.py).
한 번에 전부 프롬프트에 넣지 않고, 상황에 맞는 몇 개를 매번 다르게 고른다.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from .checks import split_messages

MEMBERS = frozenset({"ver", "otum", "hyun", "hiems", "anjo"})
TAGS: dict[str, frozenset[str]] = {
    "time": frozenset({"morning", "midday", "afternoon", "rest"}),
    "event": frozenset({"meal", "practice", "stage", "app_glitch", "member_drop_in", "idle", "outside_world"}),
    "fan_reply": frozenset({"praise", "worry", "tease", "outside_world", "apology", "none"}),
    "mood": frozenset({"bored", "happy", "tired", "excited", "sulky"}),
    "layer": frozenset({"surface", "cover", "leak"}),
}
REQUIRED_TAGS = ("time", "event", "fan_reply", "layer")


@dataclass(frozen=True)
class Example:
    id: str
    member: str              # member_id 또는 "joint"
    text: str
    tags: dict[str, str]
    with_: tuple[str, ...] = ()
    reveal_after_seq: int | None = 0
    context: dict = field(default_factory=dict)  # checks.check 문맥(praised 등)


def load_bank(directory: Path) -> dict[str, list[Example]]:
    bank: dict[str, list[Example]] = {}
    for f in sorted(Path(directory).glob("*.json")):
        member = f.stem
        bank[member] = [
            Example(id=d["id"], member=member, text=d["text"], tags=dict(d["tags"]),
                    with_=tuple(d.get("with", ())), reveal_after_seq=d.get("reveal_after_seq", 0),
                    context=dict(d.get("context", {})))
            for d in json.loads(f.read_text(encoding="utf-8"))
        ]
    return bank


def validate_bank(bank: dict[str, list[Example]]) -> None:
    problems, seen = [], set()
    for member, items in bank.items():
        if member != "joint" and member not in MEMBERS:
            problems.append(f"알 수 없는 멤버 파일: {member}")
        for e in items:
            if e.id in seen:
                problems.append(f"id 중복: {e.id}")
            seen.add(e.id)
            for key in REQUIRED_TAGS:
                if key not in e.tags:
                    problems.append(f"{e.id}: {key} 태그 없음")
            for key, value in e.tags.items():
                if key not in TAGS:
                    problems.append(f"{e.id}: 알 수 없는 태그 {key}")
                elif value not in TAGS[key]:
                    problems.append(f"{e.id}: {key}에 없는 값 {value}")
            if member == "joint" and len(set(e.with_)) < 2:
                problems.append(f"{e.id}: 합동 예시는 두 명 이상")
            if any(m not in MEMBERS for m in e.with_):
                problems.append(f"{e.id}: 알 수 없는 멤버 {e.with_}")
    if problems:
        raise ValueError("예시 은행 검증 실패:\n" + "\n".join(problems))


def speakable(examples: list[Example], published_seq: int) -> list[Example]:
    """공개된 것만. null(제작 전용)과 아직 안 온 편은 뺀다."""
    return [e for e in examples if e.reveal_after_seq is not None and e.reveal_after_seq <= published_seq]


@dataclass(frozen=True)
class Situation:
    time: str                 # 멤버의 시간 time_tag
    event: str
    fan_reply: str
    mood: str | None = None
    leak_ok: bool = False     # 두려움이 새도 되는 조건인가 (방송당 멤버당 한 번)


def _score(e: Example, s: Situation) -> int:
    return sum(e.tags.get(k) == v for k, v in (("time", s.time), ("event", s.event),
                                                ("fan_reply", s.fan_reply), ("mood", s.mood)) if v)


def select_examples(bank: dict[str, list[Example]], member_id: str, situation: Situation,
                    published_seq: int, recent: list[str], k: int = 6,
                    rng: random.Random | None = None) -> list[Example]:
    """상황에 맞는 예시 k개. recent는 최근에 쓴 id(앞이 가장 최근).

    - leak은 leak_ok일 때만, cover는 상황 태그가 하나라도 맞을 때만, surface는 늘 후보
    - 같은 event가 max(2, k//2)를 넘지 않게 섞고, 모자라면 그때 채운다
    - recent는 빼되, 모자라면 가장 오래전에 쓴 것부터 되살린다
    """
    rng = rng or random.Random()
    pool = [e for e in speakable(bank.get(member_id, []), published_seq)
            if (e.tags["layer"] != "leak" or situation.leak_ok)
            and (e.tags["layer"] == "surface" or _score(e, situation) > 0)]
    keyed = {e.id: (-_score(e, situation), rng.random()) for e in pool}
    pool.sort(key=lambda e: keyed[e.id])
    fresh = [e for e in pool if e.id not in recent]
    by_age = {i: n for n, i in enumerate(recent)}
    stale = sorted((e for e in pool if e.id in by_age), key=lambda e: -by_age[e.id])

    cap, picked, spill = max(2, k // 2), [], []
    for e in fresh:
        if len(picked) == k:
            break
        if sum(p.tags["event"] == e.tags["event"] for p in picked) < cap:
            picked.append(e)
        else:
            spill.append(e)
    for e in spill + stale:
        if len(picked) == k:
            break
        picked.append(e)
    return picked


# 반복·복붙 검사 ---------------------------------------------------------------
# shortcut: 실측 전 임시 문턱값. 방송 로그로 오탐·누락을 보고 조정한다
REPEAT_THRESHOLD = 0.6
COPY_THRESHOLD = 0.7
MIN_CHARS = 5  # 이보다 짧은 메시지('응', 'ㅋㅋㅋ')는 비교하지 않는다


def _letters(s: str) -> str:
    return re.sub(r"[\W_]+", "", s)  # \W에 공백도 들어 있다


def _grams(s: str) -> set[str]:
    t = _letters(s)
    return {t[i:i + 3] for i in range(len(t) - 2)} if len(t) >= 3 else {t}


def _jaccard(ga: set[str], gb: set[str]) -> float:
    return len(ga & gb) / len(ga | gb) if ga | gb else 0.0


def similarity(a: str, b: str) -> float:
    """글자 3-gram 자카드. 공백·문장부호는 뺀다."""
    return _jaccard(_grams(a), _grams(b))


def repetition_issues(text: str, recent_texts: list[str], example_texts: list[str]) -> list[str]:
    """'copy'(예시를 거의 그대로) / 'repeat'(최근에 한 말을 또) 코드 목록."""
    def grams(texts: list[str]) -> list[set[str]]:  # 메시지마다 한 번만 만든다
        return [_grams(m) for t in texts for m in split_messages(t) if len(_letters(m)) >= MIN_CHARS]

    mine, examples, recent = grams([text]), grams(example_texts), grams(recent_texts)
    issues = []
    if any(_jaccard(m, e) >= COPY_THRESHOLD for m in mine for e in examples):
        issues.append("copy")
    if any(_jaccard(m, r) >= REPEAT_THRESHOLD for m in mine for r in recent):
        issues.append("repeat")
    return issues
