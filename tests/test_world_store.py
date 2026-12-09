"""세계 상태 저장과 모순 기록 시험."""
import asyncio
import json
from pathlib import Path

import pytest

from afterwhite.embeddings import FakeEmbedder
from afterwhite.ingest import ingest
from afterwhite.persona import load_spec
from afterwhite.world import Claim, apply_claim, init_world, load_world, resolve_locations
from test_memory import columns, rows

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
spec = load_spec(ROOT / "seed" / "personas.json")


def with_conn(url, body):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            return await body(conn)

    return asyncio.run(go())


@pytest.fixture
def world_db(db_url):
    async def body(conn):
        await ingest(conn, SEED, FakeEmbedder())  # member_state는 entities를 참조한다
        await init_world(conn, spec, 3)

    with_conn(db_url, body)
    return db_url


def contradictions(url):
    return rows(url, "SELECT speaker, subject, attr, claimed, actual FROM world_contradictions ORDER BY 1, 2, 3")


# 데이터 모델 ------------------------------------------------------------------
def test_world_contradictions_table(db_url):
    assert columns(db_url, "world_contradictions") == dict.fromkeys(
        ["contradiction_id", "speaker", "subject", "attr", "claimed", "actual", "created_at"], "NO")


# 저장 -------------------------------------------------------------------------
def test_init_world_fills_empty_tables_once(world_db):
    snapshot = "SELECT member_id, location, awake, doing, updated_at FROM member_state ORDER BY 1"
    before = rows(world_db, snapshot)
    assert [r[0] for r in before] == sorted(spec["members"])

    async def body(conn):
        await init_world(conn, spec, 3)

    with_conn(world_db, body)
    assert rows(world_db, snapshot) == before
    assert rows(world_db, "SELECT count(*) FROM world_clock") == [(1,)]


def test_load_world_computes_location_and_reads_awake_and_doing(world_db):
    async def body(conn):
        await conn.execute("UPDATE member_state SET awake = FALSE, doing = '낮잠' WHERE member_id = 'hiems'")
        return await load_world(conn, spec, 8)  # 초기 행은 seq 3에서 넣었다

    world = with_conn(world_db, body)
    assert {m: s.location for m, s in world.members.items()} == resolve_locations(spec, 8)
    assert (world.members["hiems"].awake, world.members["hiems"].doing) == (False, "낮잠")
    assert world.published_seq == 8


def test_own_awake_and_doing_update_the_state(world_db):
    async def body(conn):
        assert not await apply_claim(conn, spec, 3, Claim("ver", "ver", "awake", False))
        assert not await apply_claim(conn, spec, 3, Claim("ver", "ver", "doing", "산책"))
        return await load_world(conn, spec, 3)

    world = with_conn(world_db, body)
    assert (world.members["ver"].awake, world.members["ver"].doing) == (False, "산책")
    assert contradictions(world_db) == []


def test_own_location_claim_is_recorded_not_applied(world_db):
    here = resolve_locations(spec, 3)["ver"]

    async def body(conn):
        assert await apply_claim(conn, spec, 3, Claim("ver", "ver", "location", "place.human_world"))
        assert not await apply_claim(conn, spec, 3, Claim("ver", "ver", "location", here))

    with_conn(world_db, body)
    assert contradictions(world_db) == [("ver", "ver", "location", "place.human_world", here)]
    assert rows(world_db, "SELECT location FROM member_state WHERE member_id = 'ver'") == [(here,)]


def test_claim_about_another_member_is_never_applied(world_db):
    async def body(conn):
        assert await apply_claim(conn, spec, 3, Claim("hanbi", "hiems", "awake", False))
        assert not await apply_claim(conn, spec, 3, Claim("hanbi", "hiems", "awake", True))
        # 아직 아무도 말하지 않은 doing과는 어긋날 수 없다
        assert not await apply_claim(conn, spec, 3, Claim("hanbi", "hiems", "doing", "낮잠"))
        await apply_claim(conn, spec, 3, Claim("hiems", "hiems", "doing", "산책"))
        assert await apply_claim(conn, spec, 3, Claim("hanbi", "hiems", "doing", "낮잠"))
        return await load_world(conn, spec, 3)

    world = with_conn(world_db, body)
    assert (world.members["hiems"].awake, world.members["hiems"].doing) == (True, "산책")
    assert contradictions(world_db) == [("hanbi", "hiems", "awake", "False", "True"),
                                        ("hanbi", "hiems", "doing", "낮잠", "산책")]


@pytest.mark.parametrize("claim", [Claim("ver", "nobody", "awake", True), Claim("ver", "ver", "location; DROP", "x")])
def test_apply_claim_rejects_unknown_subject_or_attr(world_db, claim):
    async def body(conn):
        with pytest.raises(ValueError):
            await apply_claim(conn, spec, 3, claim)

    with_conn(world_db, body)
