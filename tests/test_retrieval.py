"""검색 시험. `handwritten` 표시는 사람이 함수 본문을 쓴 뒤 지운다."""
import asyncio
import time
import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from afterwhite import retrieval
from afterwhite.canon import Audience, Canon, excluded_by_limits, fact_key
from afterwhite.embeddings import FakeEmbedder
from afterwhite.ingest import ingest
from afterwhite.persona import load_spec
from afterwhite.retrieval import (AllFacts, HybridSearch, hybrid_search, keyword_search, make_source, rrf,
                                  vector_search)

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
canon = Canon.from_dict(SEED)
spec = load_spec(ROOT / "seed" / "personas.json")
MEMBERS = list(spec["members"])


def key_of(fact):
    return fact_key(fact.entity_id, fact.statement)


def speakable(member_id, seq):
    excluded = excluded_by_limits(canon, spec, member_id)
    return [f for f in canon.visible_facts(Audience.FAN, seq) if key_of(f) not in excluded]


# 지식 한계와 사실 공급원 -------------------------------------------------------
@pytest.mark.parametrize("member_id", MEMBERS)
def test_excluded_by_limits_follows_the_spec(member_id):
    expected = {key_of(f) for limit in spec["knowledge_limits"] if member_id not in limit["known_by"]
                for f in canon.facts
                if f.entity_id == limit["entity_id"] and limit["fact_contains"] in f.statement}
    assert excluded_by_limits(canon, spec, member_id) == frozenset(expected)


def test_some_member_has_a_knowledge_limit():
    assert any(excluded_by_limits(canon, spec, m) for m in MEMBERS)
    assert excluded_by_limits(canon, {}, "ver") == frozenset()


@pytest.mark.parametrize("seq", range(0, 9))
@pytest.mark.parametrize("member_id", MEMBERS)
def test_all_facts_is_visible_minus_limits(member_id, seq):
    got = asyncio.run(AllFacts(canon, spec).facts(member_id, seq, "아무 말"))
    assert got == [f.statement for f in speakable(member_id, seq)]


def test_hybrid_search_source_maps_keys_and_drops_what_must_not_be_said(monkeypatch):
    """DB 사본이 낡아 숨은 키가 올라와도 문장으로 바꾸지 않는다."""
    member = next(m for m in MEMBERS if excluded_by_limits(canon, spec, m))
    first, second = speakable(member, 8)[:2]
    stale = [key_of(f) for f in canon.hidden_from_fans(8)] + list(excluded_by_limits(canon, spec, member))
    seen = {}

    async def stub(pool, embedder, query, **kwargs):
        seen.update(pool=pool, embedder=embedder, query=query, **kwargs)
        return [key_of(second), *stale, "없는 키", key_of(first)]

    monkeypatch.setattr(retrieval, "hybrid_search", stub)
    got = asyncio.run(HybridSearch("pool", "embedder", canon, spec).facts(member, 8, "질문"))
    assert got == [second.statement, first.statement]
    assert seen == {"pool": "pool", "embedder": "embedder", "query": "질문", "published_seq": 8,
                    "excluded": excluded_by_limits(canon, spec, member)}


def test_make_source_by_name():
    assert isinstance(make_source("all", canon, spec), AllFacts)
    assert isinstance(make_source("hybrid", canon, spec, pool=object(), embedder=FakeEmbedder()), HybridSearch)


@pytest.mark.parametrize("name", ["hybrid", "vector"])
def test_make_source_rejects_bad_settings(name):
    with pytest.raises(ValueError):
        make_source(name, canon, spec)


def test_rrf_sums_ranks():
    assert rrf([["a", "b", "c"], ["b", "c", "a"]]) == ["b", "a", "c"]


def test_rrf_keeps_items_found_by_one_side():
    assert rrf([["a", "b"], ["b"]]) == ["b", "a"]


def test_rrf_empty_input():
    assert rrf([]) == []
    assert rrf([[], []]) == []


@pytest.fixture
def ingested(db_url):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as conn:
            await ingest(conn, SEED, FakeEmbedder())

    asyncio.run(go())
    return db_url


async def search(conn, which, text, *, seq=8, excluded=frozenset(), model="fake", k=100):
    kwargs = {"published_seq": seq, "excluded": excluded, "embed_model": model, "k": k}
    if which == "vector":
        [qvec] = await FakeEmbedder().embed([text])
        return await vector_search(conn, qvec, **kwargs)
    return await keyword_search(conn, text, **kwargs)


def with_conn(url, body):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            return await body(conn)

    return asyncio.run(go())


@pytest.mark.parametrize("which", ["vector", "keyword"])
def test_search_respects_release_point(ingested, which):
    async def body(conn):
        for seq in range(0, 9):
            allowed = {key_of(f) for f in canon.visible_facts(Audience.FAN, seq)}
            for f in canon.facts:   # 숨은 문장 그대로 물어도 나오면 안 된다
                got = await search(conn, which, f.statement, seq=seq)
                assert set(got) <= allowed
                assert key_of(f) not in allowed or key_of(f) in got

    with_conn(ingested, body)


@pytest.mark.parametrize("which", ["vector", "keyword"])
@pytest.mark.parametrize("change", [
    "UPDATE facts SET superseded_by = fact_id WHERE fact_key = %s",
    "UPDATE facts SET layer = 'production' WHERE fact_key = %s",
    "UPDATE chunks SET scope = 'production' WHERE fact_id = (SELECT fact_id FROM facts WHERE fact_key = %s)",
], ids=["superseded", "layer", "scope"])
def test_search_filters_rows(ingested, which, change):
    target = canon.visible_facts(Audience.FAN, 8)[0]

    async def body(conn):
        assert key_of(target) in await search(conn, which, target.statement)
        await conn.execute(change, (key_of(target),))
        assert key_of(target) not in await search(conn, which, target.statement)

    with_conn(ingested, body)


@pytest.mark.parametrize("which", ["vector", "keyword"])
def test_search_filters_excluded_model_and_limit(ingested, which):
    target = canon.visible_facts(Audience.FAN, 8)[0]

    async def body(conn):
        got = await search(conn, which, target.statement, excluded=frozenset({key_of(target)}))
        assert key_of(target) not in got
        assert await search(conn, which, target.statement, model="other") == []
        assert await search(conn, which, target.statement, k=1) == [key_of(target)]

    with_conn(ingested, body)


def test_keyword_search_leaves_out_facts_nothing_like_the_query(ingested):
    async def body(conn):   # 점수 0인 사실까지 채워 주면 rrf로 합칠 때 엉뚱한 순위가 섞인다
        assert await search(conn, "keyword", "zzzqqq xxxwww") == []

    with_conn(ingested, body)


def test_hybrid_search_runs_both_searches_at_the_same_time(monkeypatch):
    from afterwhite import retrieval

    async def slow(*args, **kwargs):   # 0.2초 걸리는 가짜 검색 둘
        await asyncio.sleep(0.2)
        return ["a"]

    class Pool:
        @asynccontextmanager
        async def connection(self):
            yield None

    monkeypatch.setattr(retrieval, "vector_search", slow)
    monkeypatch.setattr(retrieval, "keyword_search", slow)

    async def go():
        started = time.perf_counter()
        await hybrid_search(Pool(), FakeEmbedder(), "질문", published_seq=8, excluded=frozenset())
        return time.perf_counter() - started

    assert asyncio.run(go()) < 0.35   # 차례로 하면 0.4초 이상


class _CountingPool:
    def __init__(self, pool):
        self.pool, self.now, self.peak = pool, 0, 0

    @asynccontextmanager
    async def connection(self):
        async with self.pool.connection() as conn:
            self.now += 1
            self.peak = max(self.peak, self.now)
            try:
                yield conn
            finally:
                self.now -= 1


def test_hybrid_search_uses_two_connections_and_returns_k(ingested):
    from psycopg_pool import AsyncConnectionPool

    target = canon.visible_facts(Audience.FAN, 8)[0]
    excluded = frozenset({key_of(target)})

    async def go():
        async with AsyncConnectionPool(ingested, min_size=2, max_size=2, open=False) as pool:
            counting = _CountingPool(pool)
            got = await hybrid_search(counting, FakeEmbedder(), target.statement, published_seq=8,
                                      excluded=excluded, k=3)
            return got, counting.peak

    got, peak = asyncio.run(go())
    assert peak == 2
    assert len(got) == len(set(got)) == 3
    assert set(got) <= {key_of(f) for f in canon.visible_facts(Audience.FAN, 8)} - excluded
