"""결정 로그: DB가 원본이다. 적재가 지우지 않고, 많아지면 affects로 고른다."""
import asyncio
import copy
import json
from pathlib import Path

import psycopg

from afterwhite import decisions
from afterwhite.canon import Canon
from afterwhite.embeddings import FakeEmbedder
from afterwhite.guard import Guard
from afterwhite.ingest import ingest
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
spec = load_spec(ROOT / "seed" / "personas.json")
NEW = {"decided_on": "2026-12-20", "decision": "새 결정", "reason": "이유",
       "rejected": [{"option": "새 버린 안", "why_rejected": "이유"}], "affects": ["ver"]}


def run(url, body):
    async def go():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            return await body(conn)

    return asyncio.run(go())


def test_recorded_decision_comes_back_in_the_seed_shape(db_url):
    async def body(conn):
        await decisions.record(conn, NEW)
        return await decisions.load(conn)

    assert run(db_url, body) == [NEW]


def test_ingest_keeps_decisions_recorded_since_and_seeds_only_an_empty_log(db_url):
    async def body(conn):
        await ingest(conn, SEED, FakeEmbedder())
        await decisions.record(conn, NEW)
        await ingest(conn, SEED, FakeEmbedder())
        return await decisions.load(conn)

    got = run(db_url, body)
    assert len(got) == len(SEED["decisions"]) + 1 and NEW in got


def pile(n):
    """대상이 없는 것, 멤버 하나, 다른 멤버 하나를 날짜 순으로 쌓는다."""
    kinds = [[], ["ver"], ["otum"]]
    return [{"decided_on": f"2026-12-{day:02d}", "decision": f"d{day}", "reason": "r",
             "rejected": [{"option": f"안{day}", "why_rejected": "x"}], "affects": kinds[day % 3]}
            for day in range(1, n + 1)]


def test_pick_keeps_everything_while_under_the_limit():
    assert decisions.pick(pile(5), "ver", 10) == pile(5)


def test_pick_prefers_the_focus_member_then_global_then_newest():
    got = decisions.pick(pile(12), "ver", 6)
    names = [d["decision"] for d in got]
    assert len(got) == 6
    assert all("ver" in d["affects"] for d in got[:4])   # ver 것은 4개(day 1,4,7,10) 모두 먼저
    assert names[4:] == ["d12", "d9"]                    # 다음은 대상 없는 것, 최신 순
    assert not any("otum" in d["affects"] for d in got)  # 다른 멤버 것은 밀린다


def test_pick_without_a_focus_takes_global_then_newest():
    got = decisions.pick(pile(12), None, 4)
    assert [d["decision"] for d in got] == ["d12", "d9", "d6", "d3"]


def test_rejected_options_in_the_prompt_are_capped_but_the_code_check_sees_all():
    seed = copy.deepcopy(SEED)
    seed["decisions"] = pile(12)
    guard = Guard(Canon.from_dict(seed), spec)
    shown = {o for o, _ in asyncio.run(guard.rejected_options("ver", limit=6))}
    assert len(shown) == 6 and "안1" in shown and "안2" not in shown
    assert len(asyncio.run(guard.rejected_options())) == 12
