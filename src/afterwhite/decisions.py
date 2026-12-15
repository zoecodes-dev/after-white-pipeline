"""결정 로그. 원본은 DB다. seed의 결정은 로그가 빌 때 한 번만 넣는다."""
from __future__ import annotations

import json

# 프롬프트에 올리는 결정 수의 상한. 넘치면 pick이 고른다
PROMPT_DECISIONS = 10


def row(d: dict) -> tuple:
    """INSERT 값. 필수 키가 없으면 KeyError(적재 전에 seed를 거르는 데에도 쓴다)."""
    return (d["decided_on"], d["decision"], d["reason"], json.dumps(d.get("rejected", []), ensure_ascii=False),
            d.get("affects", []))


async def record(conn, d: dict) -> None:
    await conn.execute("INSERT INTO decisions (decided_on, decision, reason, rejected, affects) "
                       "VALUES (%s, %s, %s, %s::jsonb, %s)", row(d))


async def load(conn) -> list[dict]:
    cursor = await conn.execute("SELECT decided_on, decision, reason, rejected, affects FROM decisions "
                                "ORDER BY decided_on, decision_id")
    return [{"decided_on": on.isoformat(), "decision": decision, "reason": reason, "rejected": rejected,
             "affects": affects} for on, decision, reason, rejected, affects in await cursor.fetchall()]


def pick(decisions: list[dict], member_id: str | None, limit: int) -> list[dict]:
    # shortcut: 태그·날짜만 보고 지금 쓰는 내용은 보지 않는 자르기다. 결정이 limit을 넘기 전에
    # hybrid_search로 결정 청크를 찾는 방식으로 바꾼다(질의는 이야기 단계 요약과 중심 멤버)
    """limit을 넘으면 중심 멤버에 걸린 것, 대상이 없는(전체에 걸린) 것, 나머지 순으로, 같으면 최신부터 고른다."""
    if len(decisions) <= limit:
        return decisions

    def rank(d: dict) -> int:
        return 0 if member_id in d["affects"] else 1 if not d["affects"] else 2

    newest = sorted(decisions, key=lambda d: d["decided_on"], reverse=True)
    return sorted(newest, key=rank)[:limit]
