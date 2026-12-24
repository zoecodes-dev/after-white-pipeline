"""방송 지연 측정(NFR2): 첫 메시지 p50/p95와 선택·검색·생성·검사·전송 시간.

답장·방송·기억 행을 남기므로 방송 DB가 아닌 측정 전용 DB를 쓴다(schema.sql 적용과 ingest 먼저).

실제 측정(API 키와 서버 설정 환경 변수 필요, 비용이 든다):
  MEASURE_DATABASE_URL=... PUBLISHED_SEQ=4 BACKEND=openai MODEL=... SELECTOR_MODEL=... OPENAI_API_KEY=... \\
  python scripts/measure_broadcast.py --rounds 3
구독 로그인 측정(본인 테스트 전용, 키 없이. CLI 시작 시간이 섞여 제출용 지연이 아니다):
  MEASURE_DATABASE_URL=... python scripts/measure_broadcast.py --cli claude-sonnet-5-5 claude-haiku-5-5 --rounds 3
스크립트 확인(모델·키 없이. 나오는 수치는 지연이 아니다):
  MEASURE_DATABASE_URL=... python scripts/measure_broadcast.py --fake

묶음 대기(10초)는 재지 않는다. first_message는 선택이 끝난 때부터이고 NFR2는 첫 답장(reply_rank 0)만 센다.
검사 모델의 영향은 CHECKER_MODEL을 켜고 끈 두 번의 check와 차단 수를 비교한다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import uuid
from pathlib import Path
from typing import Mapping

from afterwhite import server
from afterwhite.embeddings import FakeEmbedder
from afterwhite.llm import ClaudeCLIBackend, FakeBackend, Meter, Usage
from afterwhite.report import percentiles

ROOT = Path(__file__).resolve().parents[1]
VIEWERS = 10
STAGES = ("first_message", "select", "wait", "search", "generate", "check", "send", "total")


def report(runs: list[tuple[int, str, int, dict]]) -> str:
    """runs: (reply_rank, status, blocked_count, stage_ms)."""
    lines = [f"실행 {len(runs)}건, 시청자 {VIEWERS}명, 차단 {sum(r[2] for r in runs)}건, 상태 "
             + ", ".join(f"{s} {sum(r[1] == s for r in runs)}" for s in ("sent", "blocked", "timeout", "error"))]
    first_replies = sum(r[0] == 0 for r in runs)
    for stage in STAGES:
        values = [ms[stage] for rank, _, _, ms in runs if stage in ms and (stage != "first_message" or rank == 0)]
        spread = "p50 {:.1f}ms, p95 {:.1f}ms".format(*percentiles(values)) if values else "-"
        if stage == "first_message" and first_replies:
            # 못 보낸 실행은 p50/p95에 없다. 느린 실행일수록 빠지므로 건수를 같은 줄에 둔다
            unsent = first_replies - len(values)
            warning = " - 미전송이 있어 목표와 바로 비교하지 않는다" if unsent else ""
            lines.append(f"{stage}: {spread} ({len(values)}/{first_replies}건, 미전송 {unsent}){warning}")
        elif values:
            lines.append(f"{stage}: {spread} ({len(values)}건)")
    return "\n".join(lines) + "\n목표(NFR2, 가정): first_message p50 3000ms, p95 6000ms"


def cache_line(usages: list[Usage]) -> str:
    read, write = sum(u.cache_read for u in usages), sum(u.cache_write for u in usages)
    if not read and not write:
        return "캐시(생성+기억 추출): 기록 없음(안 걸렸거나 이 백엔드가 알리지 않음)"
    total = sum(u.input_tokens for u in usages)
    return (f"캐시(생성+기억 추출): 읽은 호출 {sum(u.cache_read > 0 for u in usages)}/{len(usages)}건, "
            f"입력 토큰 {total} 중 읽기 {read}({read / total:.0%}), 쓰기 {write}")


async def main(argv: list[str] | None = None, env: Mapping[str, str] = os.environ) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=1, help="시나리오 답장을 몇 번 돌릴지")
    ap.add_argument("--fake", action="store_true", help="가짜 모델·임베더로 스크립트만 확인")
    ap.add_argument("--cli", nargs=2, metavar=("생성모델", "선택모델"), help="Claude 구독 로그인 CLI로 잰다")
    args = ap.parse_args(argv)
    url = env.get("MEASURE_DATABASE_URL")
    if not url or url == env.get("DATABASE_URL"):
        raise SystemExit("방송 DB와 다른 MEASURE_DATABASE_URL이 필요합니다")

    if args.fake:
        settings = server.Settings(url, 4, "fake", "fake", "fake", None, "fake", "all")
        backend, selector, checker = FakeBackend("아 잠깐 / 오늘도 왔어"), FakeBackend('{"picks": [1]}'), None
        embedder = FakeEmbedder()
    elif args.cli:
        settings = server.Settings(url, 4, "claude-cli", *args.cli, None, "bge-m3", "hybrid")
        backend, selector, checker = *(ClaudeCLIBackend(m) for m in args.cli), None
        embedder = server.make_embedder(settings.embedder)
    else:
        try:
            settings = server.load_settings({**env, "DATABASE_URL": url})
        except ValueError as e:
            raise SystemExit(str(e)) from None
        backend, selector, checker = server.make_models(settings)
        embedder = server.make_embedder(settings.embedder)

    backend = Meter(backend)  # 방송 DB에는 캐시 칸이 없어 여기서 모은다

    from psycopg_pool import AsyncConnectionPool  # 선택 의존성

    cases = json.loads((ROOT / "seed" / "eval_love.json").read_text(encoding="utf-8"))["cases"]
    async with AsyncConnectionPool(url, min_size=1, max_size=10, open=False) as pool:
        station = await server.build_station(pool, settings, backend, selector, checker, embedder)
        viewers = [station.hub.subscribe() for _ in range(VIEWERS)]
        async with pool.connection() as conn:
            cursor = await conn.execute("SELECT COALESCE(MAX(run_id), 0) FROM broadcast_runs")
            [before] = await cursor.fetchone()
        for _ in range(args.rounds):
            for case in cases:
                await station.intake.accept(uuid.uuid4(), case["member"], case["reply"])
            batches = {m: [q.get_nowait() for _ in range(q.qsize())] for m, q in station.intake.queues.items()}
            await asyncio.gather(*(station.handle_batch(m, b) for m, b in batches.items() if b))
        async with pool.connection() as conn:
            cursor = await conn.execute(
                "SELECT reply_rank, status, blocked_count, stage_ms FROM broadcast_runs WHERE run_id > %s", (before,))
            runs = await cursor.fetchall()
        for viewer in viewers:
            station.hub.unsubscribe(viewer)
    if args.fake:
        print("가짜 모델 실행: 아래 수치는 NFR2 측정값이 아니다")
    if args.cli:
        print("구독 CLI 실행: 호출마다 CLI 시작 시간이 섞인다. API 지연과 비교하지 않는다")
    print(report(runs) if runs else "실행 기록이 없습니다")
    print(cache_line(backend.usages))


if __name__ == "__main__":
    asyncio.run(main())
