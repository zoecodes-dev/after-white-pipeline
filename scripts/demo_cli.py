"""녹화용 채팅 앱. 본인 Claude·ChatGPT 구독 CLI로 이 컴퓨터에서만 돈다.

배포 서버가 아니다. 서버(afterwhite.server)는 계속 API 백엔드만 받는다.
CLI는 호출마다 새로 떠서 느리므로 시간 제한을 늘린다. 여기서 보이는 시간은 방송 지연이 아니다.

준비(처음 한 번. schema.sql 적용과 ingest):
  createdb afterwhite_demo_cli && psql -f schema.sql afterwhite_demo_cli
  BGE_M3_BACKEND=ollama DATABASE_URL=postgresql:///afterwhite_demo_cli python -m afterwhite.ingest
실행(올라마를 켜 두고):
  DEMO_DATABASE_URL=postgresql:///afterwhite_demo_cli python scripts/demo_cli.py --port 8001
  DEMO_DATABASE_URL=postgresql:///afterwhite_demo_gpt python scripts/demo_cli.py --port 8002 --backend gpt
  (DB는 모델마다 따로 준비한다. 같이 쓰면 한 모델이 한 말을 다른 모델이 자기 기억으로 읽는다)
"""
from __future__ import annotations

import argparse
import os
from typing import Mapping

import uvicorn

from afterwhite import broadcast, replies, server
from afterwhite.embeddings import make_embedder
from afterwhite.llm import ClaudeCLIBackend, CodexCLIBackend, FakeBackend

# 같은 급끼리. sonnet 같은 별칭은 CLI 업데이트 때 다른 모델이 된다
MODELS = {"claude": (ClaudeCLIBackend, "claude-sonnet-5-5"), "gpt": (CodexCLIBackend, "gpt-6.2-sol")}
TIMEOUTS = (60.0, 90.0)  # (첫 조각, 전체) 초
BATCH_WAIT_S = 0.3       # 혼자 쓰므로 답장을 10초씩 모으지 않는다


def make_app(url: str, seq: int, backend: str = "claude"):
    cli, model = MODELS[backend]
    replies.BATCH_WAIT_S, broadcast.SEARCH_TIMEOUT_S = BATCH_WAIT_S, 5.0
    build = server.build_station

    async def patient(*args, **kwargs):
        station = await build(*args, **kwargs)
        station.timeouts = TIMEOUTS
        return station

    server.build_station = patient
    settings = server.Settings(url, seq, cli.name, model, "규칙", None, "bge-m3", "hybrid")
    return server.create_app(settings, backend=cli(model),
                             selector=FakeBackend("{}"),  # 답장이 하나뿐이라 모델 없이 규칙으로 고른다. CLI로 부르면 3~21초 늦는다
                             embedder=make_embedder("bge-m3"))


def main(argv: list[str] | None = None, env: Mapping[str, str] = os.environ) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", type=int, default=4, choices=range(9), help="공개된 마지막 편")
    ap.add_argument("--backend", choices=list(MODELS), default="claude")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)
    url = env.get("DEMO_DATABASE_URL")
    if not url or url == env.get("DATABASE_URL"):
        raise SystemExit("방송 DB와 다른 DEMO_DATABASE_URL이 필요합니다")
    os.environ.setdefault("BGE_M3_BACKEND", "ollama")
    uvicorn.run(make_app(url, args.seq, args.backend), host="127.0.0.1", port=args.port,
                timeout_graceful_shutdown=1)  # 없으면 열린 화면이 닫힐 때까지 Ctrl+C를 눌러도 꺼지지 않는다


if __name__ == "__main__":
    main()
