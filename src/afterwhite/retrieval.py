"""멤버가 말해도 되는 사실 고르기.

방식은 둘이고 모양이 같다: "전부 넣기"(AllFacts, 기준선)와 하이브리드 검색(HybridSearch).
제작 층을 읽는 함수는 여기에 두지 않는다.
"""
from __future__ import annotations

import asyncio
from typing import Protocol

from .canon import Canon, excluded_by_limits, fact_key, speakable_facts
from .embeddings import Embedder


class FactSource(Protocol):
    async def facts(self, member_id: str, published_seq: int, query: str) -> list[str]: ...


class AllFacts:
    """공개 정본 전부 넣기. DB가 필요 없다."""

    def __init__(self, canon: Canon, spec: dict):
        self.canon, self.spec = canon, spec

    async def facts(self, member_id: str, published_seq: int, query: str) -> list[str]:
        return [f.statement for f in speakable_facts(self.canon, self.spec, member_id, published_seq)]


class HybridSearch:
    def __init__(self, pool, embedder: Embedder, canon: Canon, spec: dict):
        self.pool, self.embedder, self.canon, self.spec = pool, embedder, canon, spec

    async def facts(self, member_id: str, published_seq: int, query: str) -> list[str]:
        keys = await hybrid_search(self.pool, self.embedder, query, published_seq=published_seq,
                                   excluded=excluded_by_limits(self.canon, self.spec, member_id))
        # DB는 사본이다. 문장은 메모리의 정본에서 가져오고, 말하면 안 되는 키는 버린다.
        allowed = {fact_key(f.entity_id, f.statement): f.statement
                   for f in speakable_facts(self.canon, self.spec, member_id, published_seq)}
        return [allowed[k] for k in keys if k in allowed]


def make_source(name: str, canon: Canon, spec: dict, *, pool=None, embedder: Embedder | None = None) -> FactSource:
    """설정값 RETRIEVAL: all | hybrid. 사람이 검색을 쓰기 전에는 all을 쓴다."""
    if name == "all":
        return AllFacts(canon, spec)
    if name == "hybrid":
        if pool is None or embedder is None:
            raise ValueError("hybrid 검색에는 pool과 embedder가 필요함")
        return HybridSearch(pool, embedder, canon, spec)
    raise ValueError(f"알 수 없는 검색 방식: {name}")


# 사람이 쓰는 함수 -------------------------------------------------------------
async def vector_search(conn, qvec: list[float], *, published_seq: int,
                        excluded: frozenset[str], embed_model: str, k: int) -> list[str]:
    """질의 벡터와 가까운 순서의 fact_key를 k개까지 돌려준다.

    한 WHERE에 모두 있어야 하는 조건:
    - facts.layer = 'canon'
    - chunks.scope = 'canon'
    - reveal_after_seq <= published_seq
    - facts.superseded_by IS NULL
    - fact_key <> ALL(excluded)
    - chunks.embed_model = embed_model  (조건 없이 벡터를 비교하지 않는다)
    """
    cursor = await conn.execute(
        "SELECT f.fact_key FROM chunks c JOIN facts f ON f.fact_id = c.fact_id "
        "WHERE c.reveal_after_seq <= %s AND f.layer = 'canon' AND c.scope = 'canon' "
        "AND f.superseded_by IS NULL AND c.embed_model = %s AND f.fact_key <> ALL(%s) "
        "ORDER BY c.embedding <=> %s::vector LIMIT %s",
        (published_seq, embed_model, list(excluded), str(qvec), k))
    rows = await cursor.fetchall()
    return [row[0] for row in rows]


async def keyword_search(conn, query: str, *, published_seq: int,
                         excluded: frozenset[str], embed_model: str, k: int) -> list[str]:
    """pg_trgm으로 질의와 비슷한 순서의 fact_key를 k개까지 돌려준다.

    한 WHERE에 모두 있어야 하는 조건:
    - facts.layer = 'canon'
    - chunks.scope = 'canon'
    - reveal_after_seq <= published_seq
    - facts.superseded_by IS NULL
    - fact_key <> ALL(excluded)
    - chunks.embed_model = embed_model  (모델마다 청크가 따로 있어 빼면 같은 사실이 겹친다)
    """
    cursor = await conn.execute(
        "SELECT f.fact_key FROM chunks c JOIN facts f ON f.fact_id = c.fact_id "
        "WHERE c.reveal_after_seq <= %s AND f.layer = 'canon' AND c.scope = 'canon' "
        "AND f.superseded_by IS NULL AND c.embed_model = %s AND f.fact_key <> ALL(%s) "
        "AND c.content %% %s ORDER BY similarity(c.content, %s) DESC LIMIT %s",
        (published_seq, embed_model, list(excluded), query, query, k))
    rows = await cursor.fetchall()
    return [row[0] for row in rows]


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    """여러 순위를 Reciprocal Rank Fusion으로 합친다. 한쪽에만 있는 항목도 남고, 빈 입력은 빈 목록."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for i, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0) + 1 / (k + i)
    return sorted(scores, key=scores.get, reverse=True)


async def hybrid_search(pool, embedder: Embedder, query: str, *, published_seq: int,
                        excluded: frozenset[str], k: int = 8) -> list[str]:
    """vector_search와 keyword_search를 병렬로 실행해 rrf로 합친 fact_key k개.

    한 연결로는 동시에 질의할 수 없으므로 pool에서 연결 두 개를 쓴다.
    embed_model에는 embedder.name을 넘긴다. 두 검색의 WHERE 조건은 각 함수 설명을 따른다.
    """
    [qvec] = await embedder.embed([query])
    kwargs = {"published_seq": published_seq, "excluded": excluded, "embed_model": embedder.name, "k": k}
    async with pool.connection() as vector_conn, pool.connection() as keyword_conn:
        by_vector, by_keyword = await asyncio.gather(
            vector_search(vector_conn, qvec, **kwargs), keyword_search(keyword_conn, query, **kwargs))
    return rrf([by_vector, by_keyword])[:k]
