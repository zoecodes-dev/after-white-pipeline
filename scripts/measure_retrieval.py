"""검색 측정. 검색 함수를 사람이 쓴 뒤 실행한다. 결과는 EXPERIMENTS.md에 옮긴다.

실행: DATABASE_URL=... [EMBEDDER=bge-m3|openai] python scripts/measure_retrieval.py
(먼저 같은 EMBEDDER로 python -m afterwhite.ingest)

보는 것: 임베딩 지연, 하이브리드 검색 p95(NFR2 300ms), hnsw 인덱스 유무와 iterative_scan에 따른
지연·결과 수, pg_trgm의 한국어 결과.
"""
from __future__ import annotations

import asyncio
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from afterwhite.canon import Canon, fact_key  # noqa: E402
from afterwhite.embeddings import make_embedder  # noqa: E402
from afterwhite.retrieval import hybrid_search, keyword_search, vector_search  # noqa: E402

QUERIES = ["오늘 뭐 했어?", "거울 얘기 해줘", "호수는 어떤 곳이야", "밤에 잠이 안 와", "비 오는 날 좋아해?"]
SEQ, K, REPEAT = 8, 8, 20
# 이름: 그 측정 전에 거는 설정
VECTOR_MODES = {
    "정확 검색": ["SET enable_indexscan = off"],
    "hnsw": ["SET enable_seqscan = off"],
    "hnsw+iterative_scan": ["SET enable_seqscan = off", "SET hnsw.iterative_scan = strict_order"],
}


async def timed(call) -> tuple[float, object]:
    t0 = time.perf_counter()
    result = await call
    return (time.perf_counter() - t0) * 1000, result


def report(name: str, ms: list[float], extra: str = "") -> None:
    p95 = statistics.quantiles(ms, n=20)[-1]
    print(f"{name}: p50 {statistics.median(ms):.1f}ms, p95 {p95:.1f}ms {extra}")


async def measure(url: str) -> None:
    import psycopg
    from psycopg_pool import AsyncConnectionPool

    canon = Canon.load(ROOT / "seed" / "canon.json")
    statement_of = {fact_key(f.entity_id, f.statement): f.statement for f in canon.facts}
    embedder = make_embedder(os.environ.get("EMBEDDER", "bge-m3"))

    load_ms, _ = await timed(embedder.embed(["준비"]))
    print(f"임베더 {embedder.name}: 첫 호출 {load_ms:.0f}ms")
    report("질의 임베딩", [(await timed(embedder.embed([q])))[0] for q in QUERIES * REPEAT])
    vectors = await embedder.embed(QUERIES)
    where = {"published_seq": SEQ, "excluded": frozenset(), "embed_model": embedder.name, "k": K}

    for name, settings in VECTOR_MODES.items():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            for statement in settings:
                await conn.execute(statement)
            runs = [await timed(vector_search(conn, v, **where)) for v in vectors * REPEAT]
        report(f"벡터 검색 [{name}]", [ms for ms, _ in runs], f"최소 결과 {min(len(r) for _, r in runs)}/{K}개")

    async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
        for query in QUERIES:
            keys = await keyword_search(conn, query, **where)
            print(f"\npg_trgm '{query}': {len(keys)}개")
            for key in keys[:3]:
                print(f"  - {statement_of.get(key, key)}")

    async with AsyncConnectionPool(url, min_size=2, max_size=2, open=False) as pool:
        ms = [(await timed(hybrid_search(pool, embedder, q, published_seq=SEQ, excluded=frozenset(), k=K)))[0]
              for q in QUERIES * REPEAT]
    print()
    report("하이브리드 검색(임베딩 포함)", ms, "(NFR2 목표 p95 300ms)")


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL이 필요합니다")
    try:
        asyncio.run(measure(url))
    except NotImplementedError as e:
        raise SystemExit(f"검색 함수를 먼저 써야 합니다 ({e})") from e


if __name__ == "__main__":
    main()
