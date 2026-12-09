"""정본 스키마와 적재 시험. DB 시험은 `db_url`(임시 스키마)을 쓴다."""
import asyncio
import copy
import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from afterwhite.canon import Canon, fact_key
from afterwhite.embeddings import FakeEmbedder
from afterwhite.ingest import ingest, main

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
# 청크가 생겨도 되는 사실: 정본 층이고 공개 시점이 있는 것
SHOWABLE = [f for f in SEED["facts"] if f["layer"] == "canon" and f.get("reveal_after_seq") is not None]


def rows(url, sql, params=None):
    import psycopg  # db extra가 없어도 DB 없는 시험은 돌게 함수 안에서 읽는다

    with psycopg.connect(url, autocommit=True) as conn:
        return conn.execute(sql, params).fetchall()


# 데이터 모델 ------------------------------------------------------------------
def test_schema_declares_search_columns_and_indexes():
    """DB 없이도 도는 확인. 실제 동작은 아래 DB 시험이 본다."""
    sql = " ".join((ROOT / "schema.sql").read_text(encoding="utf-8").split())
    assert "fact_key TEXT UNIQUE NOT NULL" in sql
    assert "embed_model TEXT NOT NULL" in sql
    assert "UNIQUE (fact_id, embed_model)" in sql
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in sql
    assert "USING gin (content gin_trgm_ops)" in sql


@pytest.mark.parametrize("table,column", [("facts", "fact_key"), ("chunks", "embed_model")])
def test_new_columns_are_not_null(db_url, table, column):
    found = rows(db_url, "SELECT is_nullable FROM information_schema.columns "
                         "WHERE table_schema = current_schema AND table_name = %s AND column_name = %s",
                 (table, column))
    assert found == [("NO",)]


def test_unique_keys_and_search_indexes(db_url):
    defs = " ".join(r[0] for r in rows(db_url, "SELECT indexdef FROM pg_indexes WHERE schemaname = current_schema"))
    assert "(fact_key)" in defs
    assert "(fact_id, embed_model)" in defs
    assert "gin_trgm_ops" in defs
    assert "hnsw" in defs


# 적재 -------------------------------------------------------------------------
def load(url, seed=SEED, embedder=None):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            await ingest(conn, seed, embedder or FakeEmbedder())
    asyncio.run(go())


def snapshot(url):
    return {
        "stages": rows(url, "SELECT * FROM stages ORDER BY stage_no"),
        "episodes": rows(url, "SELECT * FROM episodes ORDER BY seq"),
        "entities": rows(url, "SELECT * FROM entities ORDER BY entity_id"),
        "facts": rows(url, "SELECT fact_id, fact_key, statement, layer, reveal_after_seq FROM facts ORDER BY fact_key"),
        "decisions": rows(url, "SELECT decided_on, decision, reason, rejected, affects FROM decisions ORDER BY decision"),
        "chunks": rows(url, "SELECT chunk_id, fact_id, scope, content, reveal_after_seq, embed_model, embedding::text "
                            "FROM chunks ORDER BY fact_id, embed_model"),
    }


def test_fact_key_depends_on_entity_and_statement():
    assert fact_key("ver", "문장") == fact_key("ver", "문장")
    assert len({fact_key("ver", "문장"), fact_key("hyun", "문장"), fact_key("ver", "다른 문장")}) == 3
    assert fact_key("a", "bc") != fact_key("ab", "c")


class _RecordingConn:
    """DB 없이 적재가 임베더에 무엇을 넘기는지 보는 대역."""

    def __init__(self):
        self.executed = 0

    @asynccontextmanager
    async def transaction(self):
        yield

    async def execute(self, sql, params=None):
        self.executed += 1

        class _Cursor:
            async def fetchone(self):
                return (1,)
        return _Cursor()


class _RecordingEmbedder(FakeEmbedder):
    def __init__(self):
        super().__init__()
        self.texts = []

    async def embed(self, texts):
        self.texts += texts
        return await super().embed(texts)


def test_hidden_and_production_facts_are_never_embedded():
    embedder = _RecordingEmbedder()
    asyncio.run(ingest(_RecordingConn(), SEED, embedder))
    assert len(SHOWABLE) < len(SEED["facts"])
    assert embedder.texts == [f["statement"] for f in SHOWABLE]


def test_invalid_seed_is_rejected_before_any_write():
    bad = copy.deepcopy(SEED)
    next(f for f in bad["facts"] if f["layer"] == "production")["reveal_after_seq"] = 1
    conn, embedder = _RecordingConn(), _RecordingEmbedder()
    with pytest.raises(ValueError, match="정본 검증 실패"):
        asyncio.run(ingest(conn, bad, embedder))
    assert conn.executed == 0 and embedder.texts == []


def test_main_needs_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        main()


def test_ingest_twice_gives_the_same_rows(db_url):
    load(db_url)
    first = snapshot(db_url)
    load(db_url)
    assert snapshot(db_url) == first
    assert len(first["facts"]) == len(SEED["facts"])
    assert len(first["decisions"]) == len(SEED["decisions"])


def test_only_showable_canon_facts_get_chunks(db_url):
    load(db_url)
    found = rows(db_url, "SELECT f.fact_key, f.layer, c.reveal_after_seq FROM chunks c JOIN facts f USING (fact_id)")
    assert {r[0] for r in found} == {fact_key(f["entity_id"], f["statement"]) for f in SHOWABLE}
    assert all(layer == "canon" and reveal is not None for _, layer, reveal in found)


def test_vectors_of_two_models_are_stored_apart(db_url):
    load(db_url)
    load(db_url, embedder=FakeEmbedder(name="other"))
    counts = rows(db_url, "SELECT embed_model, count(*) FROM chunks GROUP BY 1 ORDER BY 1")
    assert counts == [("fake", len(SHOWABLE)), ("other", len(SHOWABLE))]


def test_fact_turned_hidden_loses_its_chunks_on_reingest(db_url):
    """회귀: 낡은 청크가 남으면 숨은 문장이 검색에 걸린다."""
    load(db_url)
    load(db_url, embedder=FakeEmbedder(name="other"))
    seed = copy.deepcopy(SEED)
    target = next(f for f in seed["facts"] if f["layer"] == "canon" and f.get("reveal_after_seq") is not None)
    target["reveal_after_seq"] = None
    load(db_url, seed)
    key = fact_key(target["entity_id"], target["statement"])
    assert rows(db_url, "SELECT reveal_after_seq FROM facts WHERE fact_key = %s", (key,)) == [(None,)]
    assert rows(db_url, "SELECT count(*) FROM chunks c JOIN facts f USING (fact_id) WHERE f.fact_key = %s",
                (key,)) == [(0,)]


def test_later_reveal_reaches_chunks_of_every_model(db_url):
    load(db_url)
    load(db_url, embedder=FakeEmbedder(name="other"))
    seed = copy.deepcopy(SEED)
    target = next(f for f in seed["facts"]
                  if f["layer"] == "canon" and f.get("reveal_after_seq") is not None and f["reveal_after_seq"] < 8)
    target["reveal_after_seq"] = 8
    load(db_url, seed)
    key = fact_key(target["entity_id"], target["statement"])
    assert rows(db_url, "SELECT DISTINCT c.reveal_after_seq FROM chunks c JOIN facts f USING (fact_id) "
                        "WHERE f.fact_key = %s", (key,)) == [(8,)]


def test_fact_removed_from_seed_is_deleted(db_url):
    load(db_url)
    seed = copy.deepcopy(SEED)
    gone = seed["facts"].pop(0)
    load(db_url, seed)
    key = fact_key(gone["entity_id"], gone["statement"])
    assert rows(db_url, "SELECT count(*) FROM facts WHERE fact_key = %s", (key,)) == [(0,)]
    assert rows(db_url, "SELECT count(*) FROM chunks WHERE content = %s", (gone["statement"],)) == [(0,)]


def test_failed_ingest_changes_nothing(db_url):
    load(db_url)
    before = snapshot(db_url)
    seed = copy.deepcopy(SEED)
    seed["facts"].pop(0)
    del seed["decisions"][0]["reason"]   # 사실을 지운 뒤에 실패한다
    with pytest.raises(KeyError):
        load(db_url, seed)
    assert snapshot(db_url) == before


def test_seed_canon_loads_from_dict():
    assert len(Canon.from_dict(SEED).facts) == len(SEED["facts"])
