"""API 키로 채팅 화면을 띄운다. 같은 화면을 Claude와 GPT로 나란히 볼 수 있다.

  cp .env.example .env          # 가진 키만 채운다
  python scripts/serve.py claude    http://127.0.0.1:8001
  python scripts/serve.py gpt       http://127.0.0.1:8002

DB가 없으면 만들고 정본을 적재한다. DB는 모델마다 따로 쓴다.
같이 쓰면 한 모델이 한 말을 다른 모델이 자기 기억으로 읽는다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Mapping

import uvicorn

from afterwhite import replies, server
from afterwhite.embeddings import Embedder, make_embedder
from afterwhite.ingest import ingest

ROOT = Path(__file__).resolve().parents[1]
# 같은 급끼리. (포트, 서버 설정)
MODELS = {
    "claude": (8001, {"BACKEND": "anthropic", "MODEL": "claude-sonnet-5-5", "SELECTOR_MODEL": "claude-haiku-5-5"}),
    "gpt": (8002, {"BACKEND": "openai", "MODEL": "gpt-6.2-sol", "SELECTOR_MODEL": "gpt-6-luna"}),
}


def read_env(path: Path, env: Mapping[str, str]) -> dict[str, str]:
    """.env의 KEY=값. 셸에 이미 있는 값이 이긴다."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pairs = (l.split("=", 1) for l in map(str.strip, lines) if "=" in l and not l.startswith("#"))
    return {k.strip(): v.strip().strip("'\"") for k, v in pairs} | dict(env)


def settings_for(name: str, env: Mapping[str, str]) -> server.Settings:
    url = env.get(f"{name.upper()}_DATABASE_URL") or f"postgresql:///afterwhite_{name}"
    return server.load_settings({**env, **MODELS[name][1], "DATABASE_URL": url})


async def prepare(url: str, embedder: Embedder) -> None:
    """DB, 표, 정본이 없을 때만 만든다. 있는 대화는 건드리지 않는다."""
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    name = conninfo_to_dict(url)["dbname"]
    async with await psycopg.AsyncConnection.connect(make_conninfo(url, dbname="postgres"), autocommit=True) as conn:
        if not await (await conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))).fetchone():
            await conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
        if (await (await conn.execute("SELECT to_regclass('chunks')")).fetchone())[0] is None:
            async with conn.transaction():
                await conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
        if not await (await conn.execute("SELECT 1 FROM chunks LIMIT 1")).fetchone():
            await ingest(conn, json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8")), embedder)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=list(MODELS))
    ap.add_argument("--port", type=int)
    args = ap.parse_args(argv)
    os.environ.update(read_env(ROOT / ".env", os.environ))  # SDK와 임베더가 환경 변수에서 읽는다
    try:
        settings = settings_for(args.name, os.environ)
    except ValueError as e:
        raise SystemExit(f"{e} (.env를 확인하세요)")
    replies.BATCH_WAIT_S = 0.3  # 혼자 보므로 방송처럼 답장을 10초씩 모으지 않는다
    embedder = make_embedder(settings.embedder)
    print("DB와 임베딩을 준비합니다. 처음에는 조금 걸립니다.", flush=True)
    asyncio.run(prepare(settings.database_url, embedder))
    uvicorn.run(server.create_app(settings), host="127.0.0.1", port=args.port or MODELS[args.name][0],
                timeout_graceful_shutdown=1)


if __name__ == "__main__":
    main()
