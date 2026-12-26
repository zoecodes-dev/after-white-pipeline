"""HTTP 접수와 SSE 전송. 1:1 응답 경로는 없다.

실행 (먼저 schema.sql 적용과 같은 EMBEDDER로 `python -m afterwhite.ingest`):
  DATABASE_URL=... PUBLISHED_SEQ=4 BACKEND=openai MODEL=... SELECTOR_MODEL=... OPENAI_API_KEY=... \\
  uvicorn --factory afterwhite.server:create_app --timeout-graceful-shutdown 3
선택: PUBLISHED_AT=YYYY-MM-DD(지금 편이 나온 날), CHECKER_MODEL(전송 전 검사 모델), EMBEDDER=bge-m3|openai, RETRIEVAL=all|hybrid

guard.leak_hits가 없으면 시작을 거절한다. 혼자 시험할 때만 ALLOW_KEYWORD_GATE=1(낱말 대조만 함).

대기열과 시청자 분배는 프로세스 안에 있으므로 워커는 하나만 띄운다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, AsyncIterator, Literal, Mapping
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from . import broadcast
from .broadcast import BroadcastStore, Event, Hub, Station
from .canon import Canon
from .embeddings import Embedder, local_only, make_embedder
from .evaluation import check_retrieval
from .guard import Guard, leak_hits_written
from .examples import load_bank, validate_bank
from .life import KST, current_band, load_life, make_today
from .llm import API_BACKENDS, Backend
from .memory import Memory
from .persona import load_spec
from .replies import REPLY_MAX, ReplyIntake
from .retrieval import make_source
from .world import init_world

log = logging.getLogger(__name__)

SEED = Path(__file__).resolve().parents[2] / "seed"
VIEWER = Path(__file__).with_name("static") / "index.html"
KEEPALIVE_S = 15.0
# 배포 경로는 API 키 백엔드뿐이다. 구독 로그인 CLI 백엔드는 이 표에 넣지 않는다.
SERVER_BACKENDS = {name: (API_BACKENDS[name], key) for name, key in (
    ("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY"), ("gemini-api", "GEMINI_API_KEY"))}
REQUIRED = ("DATABASE_URL", "PUBLISHED_SEQ", "BACKEND", "MODEL", "SELECTOR_MODEL")


@dataclass(frozen=True)
class Settings:
    """키는 담지 않는다. SDK가 환경 변수에서 직접 읽는다."""

    database_url: str
    published_seq: int
    backend: str
    model: str
    selector_model: str
    checker_model: str | None
    embedder: str
    retrieval: str
    allow_keyword_gate: bool = False
    published_at: date | None = None  # 지금 편이 나온 날(KST). 있으면 그 편 주인공의 마음이 며칠 열린다


def load_settings(env: Mapping[str, str]) -> Settings:
    """모자라거나 틀리면 ValueError. 가짜 응답이 방송으로 나가지 않게 시작을 막는다."""
    missing = [name for name in REQUIRED if not env.get(name)]
    if missing:
        raise ValueError(f"설정이 필요함: {', '.join(missing)}")
    backend = env["BACKEND"]
    if backend not in SERVER_BACKENDS:
        raise ValueError(f"BACKEND는 {' | '.join(SERVER_BACKENDS)} 중 하나 (CLI 백엔드는 서버에서 쓸 수 없음)")
    embedder, retrieval = env.get("EMBEDDER") or "bge-m3", env.get("RETRIEVAL") or "all"
    if embedder not in ("bge-m3", "openai") or retrieval not in ("all", "hybrid"):
        raise ValueError("EMBEDDER는 bge-m3 | openai, RETRIEVAL은 all | hybrid")
    keys = [SERVER_BACKENDS[backend][1]] + (["OPENAI_API_KEY"] if embedder == "openai" else [])
    missing = [name for name in keys if not env.get(name)]
    if missing:
        raise ValueError(f"API 키가 필요함: {', '.join(missing)}")
    last = Canon.load(SEED / "canon.json").last_seq
    seq = int(env["PUBLISHED_SEQ"])
    if not 0 <= seq <= last:
        raise ValueError(f"PUBLISHED_SEQ는 0~{last}")
    try:
        published_at = date.fromisoformat(env["PUBLISHED_AT"]) if env.get("PUBLISHED_AT") else None
    except ValueError:
        raise ValueError("PUBLISHED_AT은 YYYY-MM-DD") from None
    return Settings(env["DATABASE_URL"], seq, backend, env["MODEL"], env["SELECTOR_MODEL"],
                    env.get("CHECKER_MODEL") or None, embedder, retrieval, env.get("ALLOW_KEYWORD_GATE") == "1",
                    published_at)


async def check_gate(settings: Settings) -> None:
    """숨은 내용 대조(leak_hits) 없이 방송을 열지 않는다."""
    if await leak_hits_written(Canon.load(SEED / "canon.json"), load_spec(SEED / "personas.json")):
        return
    if not settings.allow_keyword_gate:
        raise ValueError("guard.leak_hits가 비어 있어 시작할 수 없음 (혼자 시험할 때만 ALLOW_KEYWORD_GATE=1)")
    log.warning("ALLOW_KEYWORD_GATE: 숨은 내용을 낱말로만 대조함. 다른 사람에게 열지 말 것")


def make_models(settings: Settings) -> tuple[Backend, Backend, Backend | None]:
    """(생성, 선택, 검사) 백엔드. 검사 모델은 CHECKER_MODEL이 있을 때만."""
    api = SERVER_BACKENDS[settings.backend][0]
    checker = api(model=settings.checker_model) if settings.checker_model else None
    return api(model=settings.model), api(model=settings.selector_model), checker


async def build_station(pool, settings: Settings, backend: Backend, selector: Backend,
                        checker: Backend | None, embedder: Embedder) -> Station:
    canon = Canon.load(SEED / "canon.json")
    spec = load_spec(SEED / "personas.json")
    bank = load_bank(SEED / "examples")
    validate_bank(bank)
    await embedder.embed(["준비"])  # 모델 읽는 시간이 첫 반응에 섞이지 않게
    await check_retrieval(settings.retrieval, pool, embedder)
    async with pool.connection() as conn:
        await init_world(conn, spec, settings.published_seq)
    guard = Guard(canon, spec, local_embedder=local_only(embedder), checker=checker)
    for member_id in spec["members"]:  # 대조할 문장의 벡터도 미리 구한다. 첫 답장이 5초쯤 늦어진다
        await guard.hidden_hits("시작 전에 한 번 대조한다", member_id, settings.published_seq)
    return Station(
        ReplyIntake(pool, spec["members"]), backend, selector, canon, spec, settings.published_seq, guard,
        BroadcastStore(pool),
        source=make_source(settings.retrieval, canon, spec, pool=pool, embedder=embedder),
        memory=lambda meter: Memory(pool, embedder, meter, canon, spec, guard),
        bank=bank, published_at=settings.published_at, today=make_today(load_life(SEED / "life")[1], spec, settings.published_seq, lambda: datetime.now(KST)))


def _band_at(sent_at: str) -> dict:
    """보낸 시각의 멤버의 시간. 화면 배경색과 '지금은 ~의 시간' 표시에 쓴다."""
    try:
        at = datetime.fromisoformat(sent_at)
        if at.tzinfo is None:
            raise ValueError
    except ValueError:  # 시간대 없는 값은 추측하지 않고 지금 시각으로
        at = datetime.now(KST)
    b = current_band(at)
    return {"key": b.key, "owner": b.owner, "color": b.color, "label": b.label}


def _frame(event: Event) -> str:
    data = json.dumps({"member_id": event.member_id, "body": event.body, "sent_at": event.sent_at,
                       "band": _band_at(event.sent_at)}, ensure_ascii=False)
    return f"id: {event.broadcast_id}\nevent: message\ndata: {data}\n\n"


async def sse(hub: Hub, store: BroadcastStore, last_id: int | None,
              keepalive: float = KEEPALIVE_S) -> AsyncIterator[str]:
    """last_id 뒤를 다시 보낸 다음 실시간으로 잇는다. 처음 연결이면 지금의 마지막 id를 알려 준다.

    구독과 조회를 발행 잠금 안에서 해, 같은 메시지가 두 번 가거나 빠지지 않는다.
    조회가 상한을 넘기면 스트림을 닫는다(시청자가 다시 붙는다).
    """
    queue = None
    try:
        try:
            async with hub.lock, asyncio.timeout(broadcast.LOCKED_DB_TIMEOUT_S):
                queue = hub.subscribe()
                if last_id is None:  # data 없는 id는 이벤트 없이 Last-Event-ID만 바꾼다
                    hello, backlog = f": connected\nid: {await store.last_id()}\n\n", []
                else:
                    hello, backlog = ": connected\n\n", await store.after(last_id)
        except TimeoutError:
            log.warning("스트림 시작 조회 시간 초과")
            return
        yield hello
        for event in backlog:
            yield _frame(event)
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), keepalive)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if event is None:
                return
            yield _frame(event)
    finally:
        if queue is not None:
            hub.unsubscribe(queue)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 기본값은 모르는 필드를 무시한다

    fan_id: UUID
    to_member: Literal["ver", "otum", "hyun", "hiems", "anjo"]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REPLY_MAX,
                                           pattern=r"^[^\x00]*$")]


def create_app(settings: Settings | None = None, *, backend: Backend | None = None,
               selector: Backend | None = None, embedder: Embedder | None = None) -> FastAPI:
    """인자는 시험에서 가짜를 꽂는 자리다. 비우면 환경 변수의 설정을 쓴다."""
    settings = settings or load_settings(os.environ)
    checker = None
    if backend is None or selector is None:
        backend, selector, checker = make_models(settings)
    embedder = embedder or make_embedder(settings.embedder)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        from psycopg_pool import AsyncConnectionPool  # 선택 의존성

        await check_gate(settings)
        async with AsyncConnectionPool(settings.database_url, min_size=1, max_size=10, open=False) as pool:
            station = app.state.station = await build_station(pool, settings, backend, selector, checker, embedder)
            serving = asyncio.create_task(station.serve())
            try:
                yield
            finally:
                station.hub.close()
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)

    app = FastAPI(title="AFTER WHITE broadcast", version="1", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def viewer() -> str:
        return VIEWER.read_text(encoding="utf-8")

    @app.post("/replies", status_code=202)
    async def post_reply(reply: ReplyIn, request: Request) -> dict:
        try:
            notice = await request.app.state.station.intake.accept(reply.fan_id, reply.to_member, reply.body)
        except Exception as e:  # 본문이 섞일 수 있어 종류만 남긴다
            log.error("답장 저장 실패: %s", type(e).__name__)
            raise HTTPException(503, "저장하지 못했어요. 다시 보내 주세요.") from None
        return {"accepted": True} if notice is None else {"accepted": False, "notice": notice}

    @app.get("/stream")
    async def stream(request: Request,
                     last_event_id: Annotated[int | None, Header(ge=0, le=2**63 - 1)] = None) -> StreamingResponse:
        station = request.app.state.station
        return StreamingResponse(sse(station.hub, station.store, last_event_id), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/health")
    async def health(request: Request) -> dict:
        try:
            async with request.app.state.station.store.pool.connection(timeout=2) as conn:
                await conn.execute("SELECT 1")
        except Exception as e:
            log.error("DB 확인 실패: %s", type(e).__name__)
            raise HTTPException(503, "DB에 연결하지 못함") from None
        return {"status": "ok"}

    return app
