"""방송 반응 파이프라인: 생성 → ' / '에서 끊기 → 메시지마다 검사 → 내보내기.

버블은 글자가 아니라 메시지가 하나씩 뜬다. 그래서 토큰을 그대로 흘리지 않고,
구분자에서 메시지 하나가 완성되면 그 메시지만 검사해서 바로 보낸다.
베르처럼 끊어 보내는 멤버는 첫 메시지("아 잠깐")가 빨리 나가 체감 지연이 줄어든다.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

from .canon import Canon
from .checks import Violation, check
from .llm import Backend
from .persona import system_card, turn_reminder

SEP = re.compile(r"\s*/\s*|\n")


@dataclass
class SentMessage:
    text: str
    at_ms: float


@dataclass
class ReactionResult:
    member_id: str
    sent: list[SentMessage] = field(default_factory=list)
    blocked: list[tuple[str, list[str]]] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    first_message_ms: float | None = None
    total_ms: float = 0.0

    @property
    def text(self) -> str:
        return " / ".join(m.text for m in self.sent)


async def split_messages_stream(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    buf = ""
    async for c in chunks:
        buf += c
        parts = SEP.split(buf)
        for p in parts[:-1]:
            if p.strip():
                yield p.strip()
        buf = parts[-1]
    if buf.strip():
        yield buf.strip()


def spoiler_hits(message: str, canon: Canon, published_seq: int, member_id: str) -> list[str]:
    """보내기 전 스포일러 대조. 지금은 키워드 기반이고, 임베딩 대조로 바꿀 자리다."""
    hits = []
    for kw, reveal in SPOILER_KEYWORDS.items():
        if reveal is None or reveal > published_seq:
            if kw in message:
                hits.append(kw)
    return hits


# 공개 전에 나오면 안 되는 핵심어. None = 제작 전용(4단계 등 이후 회수)
SPOILER_KEYWORDS: dict[str, int | None] = {
    "별 자국": None,
    "밤하늘이 된": None,
    "호수의 조각": 7,
    "인간이 된": 8,
    "홀로 남": 8,
    "혼자 남": 8,
}


def build_prompt(fan_reply: str, spec: dict, member_id: str) -> str:
    return (
        f"{turn_reminder(spec, member_id)}\n\n"
        f"[위드 답장]\n{fan_reply}\n\n"
        "이 답장에 공개 반응을 보내. 메시지 사이는 ' / '로 구분해. 대사만 써."
    )


async def react(backend: Backend, canon: Canon, spec: dict, member_id: str, published_seq: int,
                fan_reply: str, context: dict | None = None) -> ReactionResult:
    ctx = {"reacting": True, **(context or {})}
    system = system_card(canon, spec, member_id, published_seq)
    prompt = build_prompt(fan_reply, spec, member_id)
    res = ReactionResult(member_id)
    t0 = time.perf_counter()
    async for msg in split_messages_stream(backend.stream(system, prompt)):
        hits = spoiler_hits(msg, canon, published_seq, member_id)
        if hits:
            res.blocked.append((msg, hits))
            break  # 누설이 보이면 그 뒤는 보내지 않는다
        now = (time.perf_counter() - t0) * 1000
        res.sent.append(SentMessage(msg, now))
        if res.first_message_ms is None:
            res.first_message_ms = now
    res.total_ms = (time.perf_counter() - t0) * 1000
    # 말투·버릇 검사는 전체 반응 단위로(버릇은 여러 메시지에 걸쳐 나타난다)
    res.violations = check(member_id, res.text, spec, ctx) if res.sent else []
    return res
