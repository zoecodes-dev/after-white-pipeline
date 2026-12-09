"""seed/canon.json을 PostgreSQL에 적재한다. 정본 테이블과 청크에 쓰는 곳은 여기뿐이다.

기준은 seed JSON이고 DB는 검색용 사본이다. 두 번 실행해도 결과가 같다.
청크(임베딩)는 layer가 canon이고 reveal_after_seq가 있는 사실만 만든다.

실행: DATABASE_URL=... [EMBEDDER=bge-m3|openai] python -m afterwhite.ingest
(schema.sql이 먼저 적용돼 있어야 한다)
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from .canon import Audience, Canon, fact_key
from .embeddings import Embedder, make_embedder

SEED_PATH = Path(__file__).resolve().parents[2] / "seed" / "canon.json"


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


async def ingest(conn, seed: dict, embedder: Embedder) -> int:
    """한 트랜잭션으로 적재하고 만든(갱신한) 청크 수를 돌려준다. conn은 psycopg AsyncConnection."""
    canon = Canon.from_dict(seed)  # 쓰기 전에 검증
    # 마지막 편까지 본 팬에게 보이는 것 = layer가 canon이고 공개 시점이 있는 사실
    showable = canon.visible_facts(Audience.FAN, max(e["seq"] for e in canon.episodes))
    # 트랜잭션을 열어둔 채 모델을 부르지 않는다
    vectors = await embedder.embed([f.statement for f in showable])

    async with conn.transaction():
        for s in seed["stages"]:
            await conn.execute(
                "INSERT INTO stages (stage_no, name, summary) VALUES (%s, %s, %s) "
                "ON CONFLICT (stage_no) DO UPDATE SET name = EXCLUDED.name, summary = EXCLUDED.summary",
                (s["stage_no"], s["name"], s["summary"]))
        for e in canon.episodes:
            await conn.execute(
                "INSERT INTO episodes (episode_code, seq, stage_no, title, focus_member, missing_thing) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (episode_code) DO UPDATE SET "
                "seq = EXCLUDED.seq, stage_no = EXCLUDED.stage_no, title = EXCLUDED.title, "
                "focus_member = EXCLUDED.focus_member, missing_thing = EXCLUDED.missing_thing",
                (e["episode_code"], e["seq"], e["stage_no"], e["title"], e.get("focus_member"),
                 e.get("missing_thing")))
        for e in canon.entities.values():
            await conn.execute(
                "INSERT INTO entities (entity_id, kind, name, aliases, attrs) VALUES (%s, %s, %s, %s, %s::jsonb) "
                "ON CONFLICT (entity_id) DO UPDATE SET kind = EXCLUDED.kind, name = EXCLUDED.name, "
                "aliases = EXCLUDED.aliases, attrs = EXCLUDED.attrs",
                (e["entity_id"], e["kind"], e["name"], e.get("aliases", []), _json(e.get("attrs", {}))))

        fact_ids = {}
        for f in canon.facts:
            key = fact_key(f.entity_id, f.statement)
            cursor = await conn.execute(
                "INSERT INTO facts (fact_key, entity_id, statement, layer, reveal_after_seq, plant_episode, "
                "payoff_stage) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (fact_key) DO UPDATE SET "
                "layer = EXCLUDED.layer, reveal_after_seq = EXCLUDED.reveal_after_seq, "
                "plant_episode = EXCLUDED.plant_episode, payoff_stage = EXCLUDED.payoff_stage RETURNING fact_id",
                (key, f.entity_id, f.statement, f.layer, f.reveal_after_seq, f.plant_episode, f.payoff_stage))
            fact_ids[key] = (await cursor.fetchone())[0]

        # seed에서 사라진 사실과 청크를 지운다
        keys = list(fact_ids)
        await conn.execute(
            "DELETE FROM chunks WHERE fact_id IN (SELECT fact_id FROM facts WHERE fact_key <> ALL(%s))", (keys,))
        await conn.execute("DELETE FROM facts WHERE fact_key <> ALL(%s)", (keys,))
        # 숨김으로 바뀐 사실의 청크는 지우고, 남은 청크의 공개 시점은 모든 모델에 맞춘다
        await conn.execute(
            "DELETE FROM chunks WHERE fact_id IN "
            "(SELECT fact_id FROM facts WHERE layer <> 'canon' OR reveal_after_seq IS NULL)")
        await conn.execute(
            "UPDATE chunks SET reveal_after_seq = facts.reveal_after_seq FROM facts "
            "WHERE chunks.fact_id = facts.fact_id")

        for f, vector in zip(showable, vectors, strict=True):
            await conn.execute(
                "INSERT INTO chunks (scope, content, fact_id, reveal_after_seq, embed_model, embedding) "
                "VALUES ('canon', %s, %s, %s, %s, %s::vector) ON CONFLICT (fact_id, embed_model) DO UPDATE SET "
                "content = EXCLUDED.content, reveal_after_seq = EXCLUDED.reveal_after_seq, "
                "embedding = EXCLUDED.embedding",
                (f.statement, fact_ids[fact_key(f.entity_id, f.statement)], f.reveal_after_seq, embedder.name,
                 str(vector)))

        # 결정 로그는 키가 없어 전부 갈아끼운다. 청크도 임베딩도 만들지 않는다.
        await conn.execute("DELETE FROM decisions")
        for d in canon.decisions:
            await conn.execute(
                "INSERT INTO decisions (decided_on, decision, reason, rejected, affects) "
                "VALUES (%s, %s, %s, %s::jsonb, %s)",
                (d["decided_on"], d["decision"], d["reason"], _json(d.get("rejected", [])), d.get("affects", [])))
    return len(showable)


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL이 필요합니다")
    embedder = make_embedder(os.environ.get("EMBEDDER", "bge-m3"))
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))

    async def run() -> int:
        import psycopg  # 선택 의존성

        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            return await ingest(conn, seed, embedder)

    print(f"적재 완료: 청크 {asyncio.run(run())}개 ({embedder.name})")


if __name__ == "__main__":
    main()
