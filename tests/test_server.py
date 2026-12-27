"""HTTP·SSE·시작 조건 시험. 가짜 모델만 쓴다."""
import asyncio
import importlib.util
import json
import os
import time
import uuid
from pathlib import Path

import pytest

if not os.environ.get("CI"):
    pytest.importorskip("fastapi", reason="server extra 없음")

from fastapi.testclient import TestClient

from afterwhite import broadcast, guard, replies, server
from afterwhite.broadcast import BroadcastStore, Event, Hub
from afterwhite.embeddings import FakeEmbedder
from afterwhite.ingest import ingest
from afterwhite.llm import FakeBackend, Usage

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
FAN = str(uuid.UUID(int=7))
ENV = {"DATABASE_URL": "postgresql://nobody@127.0.0.1:1/none", "PUBLISHED_SEQ": "4", "BACKEND": "openai",
       "MODEL": "m", "SELECTOR_MODEL": "s", "OPENAI_API_KEY": "시험용"}


def app_for(url=None, allow="1"):
    settings = server.load_settings(ENV | {"ALLOW_KEYWORD_GATE": allow} | ({"DATABASE_URL": url} if url else {}))
    return server.create_app(settings, backend=FakeBackend("아 잠깐 / 시험 힘내"),
                             selector=FakeBackend('{"picks": [1]}'), embedder=FakeEmbedder())


# 시작 조건 -------------------------------------------------------------------
@pytest.mark.parametrize("backend", ["claude", "codex", "gemini", "agy", "fake", ""])
def test_server_rejects_cli_and_unknown_backends(backend):
    with pytest.raises(ValueError):
        server.load_settings(ENV | {"BACKEND": backend})


@pytest.mark.parametrize("change", [
    {"MODEL": ""}, {"SELECTOR_MODEL": ""}, {"DATABASE_URL": ""}, {"PUBLISHED_SEQ": ""}, {"PUBLISHED_SEQ": "99"},
    {"PUBLISHED_SEQ": "-1"}, {"OPENAI_API_KEY": ""}, {"BACKEND": "anthropic"}, {"RETRIEVAL": "vector"},
    {"EMBEDDER": "fake"}, {"PUBLISHED_AT": "어제"},
])
def test_server_does_not_start_with_missing_or_bad_settings(change):
    with pytest.raises(ValueError):
        server.load_settings(ENV | change)


def test_settings_defaults_and_no_secret_in_them():
    settings = server.load_settings(ENV)
    assert (settings.published_seq, settings.retrieval, settings.embedder, settings.checker_model) == (
        4, "all", "bge-m3", None)
    assert "시험용" not in repr(settings)
    assert server.load_settings(ENV | {"CHECKER_MODEL": "c"}).checker_model == "c"
    assert settings.published_at is None
    assert str(server.load_settings(ENV | {"PUBLISHED_AT": "2026-12-12"}).published_at) == "2026-12-12"


async def _unwritten(*args):
    raise NotImplementedError


def test_server_refuses_to_start_while_leak_hits_is_unwritten(monkeypatch):
    """회귀: 낱말 대조만으로는 다른 사람에게 열지 않는다."""
    monkeypatch.setattr(guard, "leak_hits", _unwritten)
    for allow in ("", "0", "true"):
        with pytest.raises(ValueError, match="leak_hits"):
            with TestClient(app_for(allow=allow)):
                pass


def test_keyword_gate_starts_only_with_the_flag_and_warns(monkeypatch, caplog):
    monkeypatch.setattr(guard, "leak_hits", _unwritten)
    assert not server.load_settings(ENV).allow_keyword_gate
    asyncio.run(server.check_gate(server.load_settings(ENV | {"ALLOW_KEYWORD_GATE": "1"})))
    assert "ALLOW_KEYWORD_GATE" in caplog.text


def test_written_leak_hits_needs_no_flag(monkeypatch, caplog):
    async def written(*args):
        return []

    monkeypatch.setattr(guard, "leak_hits", written)
    asyncio.run(server.check_gate(server.load_settings(ENV)))
    assert caplog.text == ""


# POST /replies ----------------------------------------------------------------
class _Intake:
    def __init__(self, error=None):
        self.got, self.error = [], error

    async def accept(self, fan_id, to_member, body):
        if self.error:
            raise self.error
        self.got.append((str(fan_id), to_member, body))


def client_with(intake):
    app = app_for()
    app.state.station = type("Station", (), {"intake": intake})()
    return TestClient(app)  # with 없이: 수명 주기(DB)를 돌리지 않는다


def test_post_reply_validates_input_at_the_boundary():
    intake = _Intake()
    client = client_with(intake)
    good = {"fan_id": FAN, "to_member": "ver", "body": "안녕"}
    assert client.post("/replies", json=good).json() == {"accepted": True}
    for bad in ({**good, "extra": 1}, {**good, "fan_id": "x"}, {**good, "to_member": "nobody"},
                {**good, "body": ""}, {**good, "body": "   "}, {**good, "body": "가" * 301},
                {**good, "body": "a\x00"}, {"fan_id": FAN, "body": "안녕"}):
        assert client.post("/replies", json=bad).status_code == 422, bad
    assert intake.got == [(FAN, "ver", "안녕")]


def test_post_reply_storage_failure_is_503():
    client = client_with(_Intake(ConnectionError("db down")))
    response = client.post("/replies", json={"fan_id": FAN, "to_member": "ver", "body": "안녕"})
    assert response.status_code == 503 and "db down" not in response.text


def test_there_is_no_one_to_one_path():
    assert {r.path for r in app_for().routes if hasattr(r, "methods")} >= {"/replies", "/stream", "/health"}
    assert not any("{" in r.path for r in app_for().routes)   # 위드별 경로가 없다


# SSE ----------------------------------------------------------------------------
class _Store:
    def __init__(self, count):
        self.events = [Event(i, "ver", f"말 {i}", "now") for i in range(1, count + 1)]

    async def after(self, last_id):
        await asyncio.sleep(0.01)
        return [e for e in self.events if e.broadcast_id > last_id]

    async def save(self):
        self.events.append(Event(len(self.events) + 1, "ver", "새 말", "now"))
        return self.events[-1]

    async def last_id(self):
        return len(self.events)


def ids(chunks):
    return [int(c.split("\n")[0].removeprefix("id: ")) for c in chunks if c.startswith("id: ")]


def test_stream_replays_then_follows_live_without_duplicates():
    async def go():
        hub, store, chunks = Hub(), _Store(3), []

        async def watch():
            async for chunk in server.sse(hub, store, 1, keepalive=0.05):
                chunks.append(chunk)

        viewer = asyncio.create_task(watch())
        await asyncio.sleep(0)                 # 재전송 조회 중에
        await hub.publish(store.save)          # 새 메시지가 끼어든다
        await asyncio.sleep(0.12)
        hub.close()
        await viewer
        return chunks, hub

    chunks, hub = asyncio.run(go())
    assert ids(chunks) == [2, 3, 4]
    assert ": keepalive\n\n" in chunks and not hub.viewers
    data = json.loads(chunks[1].split("data: ")[1])
    assert chunks[1].startswith("id: 2\nevent: message\n") and set(data) == {"member_id", "body", "sent_at", "band"}


def test_stream_without_last_event_id_sends_only_new_messages():
    async def go():
        hub, store = Hub(), _Store(3)
        chunks = server.sse(hub, store, None)
        await anext(chunks)
        await hub.publish(store.save)
        return [await anext(chunks)]

    assert ids(asyncio.run(go())) == [4]


def test_a_viewer_with_no_message_yet_can_still_resume():
    """회귀: 연결 때 받은 id로 재접속하면 사이 메시지를 받는다."""
    async def go():
        hub, store = Hub(), _Store(3)
        first = server.sse(hub, store, None)
        connected = await anext(first)
        await first.aclose()
        await hub.publish(store.save)          # 끊긴 사이
        resume = int(connected.split("id: ")[1])
        again = server.sse(hub, store, resume)
        await anext(again)
        return connected, [await anext(again)]

    connected, missed = asyncio.run(go())
    assert connected == ": connected\nid: 3\n\n" and ids(missed) == [4]


@pytest.mark.parametrize("last_id", [None, 1])
def test_a_stuck_lookup_ends_the_stream_and_frees_the_lock(last_id, monkeypatch):
    monkeypatch.setattr(broadcast, "LOCKED_DB_TIMEOUT_S", 0.01)

    class Stuck:
        async def after(self, last_id):
            await asyncio.sleep(10)

        async def last_id(self):
            await asyncio.sleep(10)

    async def go():
        hub = Hub()
        chunks = [c async for c in server.sse(hub, Stuck(), last_id)]
        return chunks, hub.lock.locked(), hub.viewers

    assert asyncio.run(asyncio.wait_for(go(), 1)) == ([], False, set())


# DB -----------------------------------------------------------------------------
@pytest.fixture
def seeded(db_url):
    import psycopg

    async def go():
        async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as conn:
            await ingest(conn, SEED, FakeEmbedder())

    asyncio.run(go())
    return db_url


def rows(url, sql):
    import psycopg

    with psycopg.connect(url) as conn:
        return conn.execute(sql).fetchall()


def test_health_checks_the_database(seeded):
    with TestClient(app_for(seeded)) as client:
        assert client.get("/health").status_code == 200

        class Down:
            def connection(self, **kw):
                raise ConnectionError("db down")

        store = client.app.state.station.store
        pool, store.pool = store.pool, Down()
        assert client.get("/health").status_code == 503
        store.pool = pool
    assert rows(seeded, "SELECT count(*) FROM member_state") == [(5,)]  # 시작할 때 세계 상태를 채운다


def test_crisis_reply_gets_the_notice_only_in_its_response(seeded):
    with TestClient(app_for(seeded)) as client:
        response = client.post("/replies", json={"fan_id": FAN, "to_member": "ver", "body": "죽고 싶어"})
        assert response.status_code == 202
        assert response.json()["accepted"] is False and "109" in response.json()["notice"]
        assert client.app.state.station.intake.queues["ver"].empty()
    assert rows(seeded, "SELECT risky FROM fan_replies") == [(True,)]


def test_reply_becomes_a_broadcast_everyone_can_replay(seeded, monkeypatch):
    monkeypatch.setattr(replies, "BATCH_WAIT_S", 0.01)
    with TestClient(app_for(seeded)) as client:
        client.post("/replies", json={"fan_id": FAN, "to_member": "ver", "body": "내일 시험이야"})
        for _ in range(200):
            if rows(seeded, "SELECT 1 FROM broadcast_runs WHERE status = 'sent'"):
                break
            time.sleep(0.02)
        client.app.state.station.hub.close()   # 끝없는 스트림은 TestClient가 읽지 못한다
        whole = client.get("/stream", headers={"Last-Event-ID": "0"})
        first_id = ids(whole.text.split("\n\n"))[0]
        later = client.get("/stream", headers={"Last-Event-ID": str(first_id)})
        assert client.get("/stream", headers={"Last-Event-ID": "-1"}).status_code == 422
        fresh = client.get("/stream")
    [(newest,)] = rows(seeded, "SELECT max(broadcast_id) FROM broadcasts")
    assert fresh.text == f": connected\nid: {newest}\n\n"
    assert whole.headers["content-type"].startswith("text/event-stream")
    assert "아 잠깐" in whole.text and "시험 힘내" in whole.text
    assert "아 잠깐" not in later.text and "시험 힘내" in later.text
    assert FAN not in whole.text and "내일 시험이야" not in whole.text


def test_a_locked_table_does_not_hold_the_publish_lock(db_url, monkeypatch):
    """실제 psycopg 조회도 상한에서 취소되고 연결은 다시 쓸 수 있다."""
    import psycopg
    from psycopg_pool import AsyncConnectionPool

    monkeypatch.setattr(broadcast, "LOCKED_DB_TIMEOUT_S", 0.2)

    async def go():
        async with AsyncConnectionPool(db_url, min_size=1, max_size=1, open=False) as pool:
            hub, store = Hub(), BroadcastStore(pool)
            async with await psycopg.AsyncConnection.connect(db_url) as blocker:
                await blocker.execute("LOCK TABLE broadcasts IN ACCESS EXCLUSIVE MODE")
                stuck = [c async for c in server.sse(hub, store, 0)]
                await blocker.rollback()
            return stuck, hub.lock.locked(), await store.last_id()

    assert asyncio.run(asyncio.wait_for(go(), 10)) == ([], False, 0)


def test_a_connected_viewer_receives_live_messages_over_real_http(seeded, monkeypatch):
    """TestClient는 응답을 다 읽은 뒤 돌려주므로, 실시간 전달은 uvicorn을 띄워 확인한다."""
    import uvicorn

    try:  # TestClient가 쓰는 것과 같은 HTTP 클라이언트(llm extra가 함께 설치한다)
        import httpx2 as httpx
    except ImportError:
        import httpx

    monkeypatch.setattr(replies, "BATCH_WAIT_S", 0.01)

    async def go():
        app = app_for(seeded)
        running = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning", timeout_graceful_shutdown=1))
        task = asyncio.create_task(running.serve())
        while not running.started:
            await asyncio.sleep(0.01)
        port = running.servers[0].sockets[0].getsockname()[1]
        got = []
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False) as client:
            async with client.stream("GET", "/stream") as stream:
                lines = stream.aiter_lines()
                assert await anext(lines) == ": connected"
                await client.post("/replies", json={"fan_id": FAN, "to_member": "ver", "body": "안녕"})
                async for line in lines:
                    if line.startswith("data: "):
                        got.append(json.loads(line.removeprefix("data: "))["body"])
                    if len(got) == 2:
                        break
        running.should_exit = True
        await task
        return got

    assert asyncio.run(asyncio.wait_for(go(), 20)) == ["아 잠깐", "시험 힘내"]


def load_measure_script():
    module_spec = importlib.util.spec_from_file_location("measure", ROOT / "scripts" / "measure_broadcast.py")
    script = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(script)
    return script


@pytest.mark.parametrize("runs,line", [
    ([(0, "sent", 0, {"first_message": 1000.0}), (0, "timeout", 0, {}), (0, "error", 0, {}),
      (1, "timeout", 0, {})],  # 둘째 답장은 세지 않는다
     "first_message: p50 1000.0ms, p95 1000.0ms (1/3건, 미전송 2) - 미전송이 있어 목표와 바로 비교하지 않는다"),
    ([(0, "blocked", 1, {})], "first_message: - (0/1건, 미전송 1) - 미전송이 있어 목표와 바로 비교하지 않는다"),
    ([(0, "sent", 0, {"first_message": 1000.0})], "first_message: p50 1000.0ms, p95 1000.0ms (1/1건, 미전송 0)"),
])
def test_measure_report_counts_unsent_first_messages(runs, line):
    assert line in load_measure_script().report(runs).splitlines()


@pytest.mark.parametrize("usages,line", [
    ([Usage(2000, 50, cache_write=1500), Usage(2000, 50, cache_read=1500)],
     "캐시(생성+기억 추출): 읽은 호출 1/2건, 입력 토큰 4000 중 읽기 1500(38%), 쓰기 1500"),
    ([Usage(2000, 50)], "캐시(생성+기억 추출): 기록 없음(안 걸렸거나 이 백엔드가 알리지 않음)"),
])
def test_measure_reports_cache_reads(usages, line):
    assert load_measure_script().cache_line(usages) == line


def test_measure_script_runs_with_a_fake_model(seeded, capsys):
    script = load_measure_script()
    asyncio.run(script.main(["--fake", "--rounds", "1"], {"MEASURE_DATABASE_URL": seeded}))
    out = capsys.readouterr().out
    for stage in ("first_message", "select", "search", "generate", "check", "send"):
        assert stage in out
    assert "p95" in out and "시청자 10명" in out and "캐시(생성+기억 추출)" in out


def test_measure_script_runs_on_the_subscription_cli(seeded, capsys, monkeypatch):
    """구독 CLI는 측정 스크립트에만 있다. 서버 설정은 계속 거절한다."""
    script, models = load_measure_script(), []

    def cli(model):
        models.append(model)
        return FakeBackend('{"picks": [1]}' if model == "haiku" else "아 잠깐 / 오늘도 왔어")

    monkeypatch.setattr(script, "ClaudeCLIBackend", cli)
    monkeypatch.setattr(script.server, "make_embedder", lambda name: FakeEmbedder())
    asyncio.run(script.main(["--cli", "sonnet", "haiku"], {"MEASURE_DATABASE_URL": seeded}))
    out = capsys.readouterr().out
    assert models == ["sonnet", "haiku"]
    assert "CLI 시작 시간" in out and "first_message" in out
    assert "claude" not in server.SERVER_BACKENDS


def load_demo_script():
    module_spec = importlib.util.spec_from_file_location("demo", ROOT / "scripts" / "demo_cli.py")
    script = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(script)
    return script


def test_demo_script_opens_only_on_this_computer(monkeypatch):
    """구독 CLI는 본인 녹화용이다. 주소를 바꾸는 옵션이 없고 서버 설정은 계속 CLI를 거절한다."""
    script, opened = load_demo_script(), {}
    monkeypatch.setattr(script.uvicorn, "run", lambda app, **kwargs: opened.update(kwargs))
    monkeypatch.setattr(script, "make_app", lambda url, seq, backend: "app")
    script.main(["--port", "8123"], {"DEMO_DATABASE_URL": "postgresql:///demo"})
    assert opened == {"host": "127.0.0.1", "port": 8123, "timeout_graceful_shutdown": 1}  # 열린 화면이 있어도 꺼진다
    with pytest.raises(SystemExit):
        script.main(["--host", "0.0.0.0"], {"DEMO_DATABASE_URL": "postgresql:///demo"})
    for env in ({}, {"DEMO_DATABASE_URL": "postgresql:///x", "DATABASE_URL": "postgresql:///x"}):
        with pytest.raises(SystemExit):
            script.main([], env)
    assert "claude" not in server.SERVER_BACKENDS


def test_demo_script_answers_a_reply_with_longer_limits(seeded, monkeypatch):
    script = load_demo_script()
    for module, name in ((replies, "BATCH_WAIT_S"), (replies, "SELECT_TIMEOUT_S"), (broadcast, "SEARCH_TIMEOUT_S")):
        monkeypatch.setattr(module, name, getattr(module, name))  # 스크립트가 바꾼 값을 시험 뒤에 되돌린다
    monkeypatch.setattr(script.server, "build_station", server.build_station)
    fake = type("Fake", (FakeBackend,), {"__init__": lambda self, model: FakeBackend.__init__(self, "아 잠깐 / 오늘도 왔어")})
    monkeypatch.setitem(script.MODELS, "claude", (fake, "claude"))
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder())
    monkeypatch.setattr(script, "BATCH_WAIT_S", 0.05)
    with TestClient(script.make_app(seeded, 4)) as client:
        station = client.app.state.station
        assert station.timeouts == script.TIMEOUTS and station.published_seq == 4
        assert client.post("/replies", json={"fan_id": str(uuid.uuid4()), "to_member": "ver", "body": "안녕"}).json() == {"accepted": True}
        for _ in range(100):
            if station.said["ver"]:
                break
            time.sleep(0.05)
        assert station.said["ver"][0] == "아 잠깐 / 오늘도 왔어"


@pytest.mark.parametrize("args, name, model", [
    ([], "claude-cli", "claude-sonnet-5-5"),
    (["--backend", "gpt"], "codex-cli", "gpt-6.2-sol"),
])
def test_demo_script_shows_the_same_app_with_claude_or_gpt(monkeypatch, args, name, model):
    script, seen = load_demo_script(), {}
    for module, attr in ((replies, "BATCH_WAIT_S"), (broadcast, "SEARCH_TIMEOUT_S"), (server, "build_station")):
        monkeypatch.setattr(module, attr, getattr(module, attr))
    monkeypatch.setattr(script, "make_embedder", lambda name: FakeEmbedder())
    monkeypatch.setattr(script.server, "create_app", lambda settings, **kw: seen.update(kw, settings=settings))
    monkeypatch.setattr(script.uvicorn, "run", lambda app, **kw: None)
    script.main(args, {"DEMO_DATABASE_URL": "postgresql:///demo"})
    assert (seen["backend"].name, seen["backend"].model, seen["settings"].model) == (name, model, model)


def test_frame_carries_member_time_of_sent_at():
    frame = server._frame(Event(7, "otum", "응", "2026-12-12T22:00:00+09:00"))
    band = json.loads(frame.split("data: ")[1])["band"]
    assert band == {"key": "winter", "owner": "hiems", "color": "#CBD6E6", "label": "히엠의 시간"}


# .env.example ------------------------------------------------------------------
def example_env():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    return dict(l.split("=", 1) for l in lines if l and not l.startswith("#"))


def load_serve_script():
    module_spec = importlib.util.spec_from_file_location("serve", ROOT / "scripts" / "serve.py")
    script = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(script)
    return script


@pytest.mark.parametrize("name, key, backend, model, selector, db", [
    ("claude", "ANTHROPIC_API_KEY", "anthropic", "claude-sonnet-5-5", "claude-haiku-5-5", "afterwhite_claude"),
    ("gpt", "OPENAI_API_KEY", "openai", "gpt-6.2-sol", "gpt-6-luna", "afterwhite_gpt"),
])
def test_env_example_serves_each_model_with_only_its_own_key(name, key, backend, model, selector, db):
    serve, env = load_serve_script(), example_env()
    assert env["ANTHROPIC_API_KEY"] == env["OPENAI_API_KEY"] == ""   # 저장소에 키를 두지 않는다
    with pytest.raises(ValueError, match=key):
        serve.settings_for(name, env)
    settings = serve.settings_for(name, env | {key: "test"})
    assert (settings.backend, settings.model, settings.selector_model) == (backend, model, selector)
    assert settings.database_url.endswith("/" + db)   # 같이 쓰면 한 모델의 말을 다른 모델이 자기 기억으로 읽는다
    assert settings.embedder == "bge-m3"              # 숨은 문장의 의미 대조는 로컬 임베딩일 때만 한다


def test_serve_does_not_make_a_single_viewer_wait_for_a_batch(monkeypatch):
    """방송용 10초 모으기가 그대로면 혼자 시험할 때 답마다 10초 늦다."""
    serve, waits = load_serve_script(), []
    monkeypatch.setattr(replies, "BATCH_WAIT_S", replies.BATCH_WAIT_S)

    async def ready(url, embedder):
        pass

    monkeypatch.setattr(serve, "read_env", lambda path, env: example_env() | {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(serve.os, "environ", {})
    monkeypatch.setattr(serve, "make_embedder", lambda name: FakeEmbedder())
    monkeypatch.setattr(serve, "prepare", ready)
    monkeypatch.setattr(serve.server, "create_app", lambda settings: "app")
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **kw: waits.append((replies.BATCH_WAIT_S, kw["host"])))
    serve.main(["gpt"])
    assert waits == [(0.3, "127.0.0.1")]


def test_env_file_is_read_but_never_overrides_the_shell(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# 설명\nA=1\nB=\nC='x=y'\n\n", encoding="utf-8")
    assert load_serve_script().read_env(f, {"A": "셸"}) == {"A": "셸", "B": "", "C": "x=y"}
    assert load_serve_script().read_env(tmp_path / "없음", {"A": "셸"}) == {"A": "셸"}


def test_serve_prepares_an_empty_database_once(db_url, monkeypatch):
    import psycopg
    serve = load_serve_script()
    with psycopg.connect(db_url, autocommit=True) as conn:   # 빈 DB처럼
        for (t,) in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = current_schema").fetchall():
            conn.execute(f'DROP TABLE "{t}" CASCADE')
    for _ in range(2):
        asyncio.run(serve.prepare(db_url, FakeEmbedder()))
        with psycopg.connect(db_url) as conn:
            assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] > 0


def test_env_file_with_keys_is_never_committed():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in ignored and ".env.example" not in ignored
