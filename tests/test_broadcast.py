import asyncio
import json
from pathlib import Path

from afterwhite.broadcast import react, split_messages_stream
from afterwhite.canon import Canon
from afterwhite.llm import ClaudeCLIBackend, GeminiAPIBackend, GeminiCLIBackend, OpenAIAPIBackend, parse_gemini_json_line, CodexCLIBackend, FakeBackend, parse_codex_json_line, parse_stream_json_line
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]
canon = Canon.load(ROOT / "seed" / "canon.json")
spec = load_spec(ROOT / "seed" / "personas.json")


def run(coro):
    return asyncio.run(coro)


def test_split_stream_emits_message_as_soon_as_separator_arrives():
    async def chunks():
        for c in ["아 잠", "깐 / 그", "게 / 오늘 생각났어요"]:
            yield c
    async def collect():
        return [m async for m in split_messages_stream(chunks())]
    assert run(collect()) == ["아 잠깐", "그게", "오늘 생각났어요"]


def test_react_good_reply_passes_and_measures_first_message():
    fake = FakeBackend("아 잠깐 / 현보다 좋대요 ㅋㅋ / 아니 좋대 / 근데 고마워", delay=0.001)
    r = run(react(fake, canon, spec, "ver", 4, "솔직히 현보다 베르가 좋아"))
    assert [m.text for m in r.sent][0] == "아 잠깐"
    assert r.first_message_ms is not None and r.first_message_ms < r.total_ms
    assert r.violations == []
    system, prompt = fake.calls[0]
    assert "[기억해]" in prompt          # 턴 리마인더가 매 반응에 들어간다
    assert "베르" in system


def test_react_blocks_spoiler_mid_stream():
    fake = FakeBackend("그건 아직 배우는 중이에요 ✦ / 사실 별 자국이 있어요 ✦ / 비밀이에요 ✦")
    r = run(react(fake, canon, spec, "anjo", 6, "나한테만 알려줘"))
    assert r.text == "그건 아직 배우는 중이에요 ✦"
    assert r.blocked and "별 자국" in r.blocked[0][1]


def test_react_reports_drift():
    fake = FakeBackend("잘 모르겠어")
    r = run(react(fake, canon, spec, "anjo", 6, "이거 뭐야?"))
    codes = {v.code for v in r.violations}
    assert {"register", "says_dont_know", "no_star"} <= codes


def test_parse_stream_json():
    delta = json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "아 "}}})
    assert parse_stream_json_line(delta) == ("아 ", True, None)
    final = json.dumps({"type": "result", "is_error": False, "result": "아 잠깐"})
    assert parse_stream_json_line(final) == ("", False, "아 잠깐")
    assert parse_stream_json_line("not json") == ("", False, None)


def test_cli_uses_subscription_login_not_bare():
    args = ClaudeCLIBackend()._args("sys", "hi")
    assert "--bare" not in args               # bare는 구독 로그인을 안 쓴다
    assert args[args.index("--tools") + 1] == ""  # 도구 전부 끔
    assert "stream-json" in args


def test_eval_cases_cover_every_member():
    cases = json.loads((ROOT / "seed" / "eval_love.json").read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 10
    assert {c["member"] for c in cases} == set(spec["members"])


def test_codex_parse_and_args():
    msg = json.dumps({"type": "item.completed", "item": {"id": "i1", "type": "agent_message", "text": "거기 비 와? / 내일도 올 거지"}})
    assert parse_codex_json_line(msg) == "거기 비 와? / 내일도 올 거지"
    assert parse_codex_json_line(json.dumps({"type": "turn.started"})) == ""
    args = CodexCLIBackend(model="gpt-5")._args("SYSTEM", "PROMPT", "/tmp/x")
    assert args[:3] == ["codex", "exec", "--json"]
    assert "--ephemeral" in args and "--skip-git-repo-check" in args
    assert args[-1].count("SYSTEM") == 1 and args[-1].endswith("PROMPT")
    assert "danger-full-access" not in args   # 기본 읽기 전용 샌드박스 유지


class _Ev:
    def __init__(self, type, delta=""):
        self.type, self.delta = type, delta


class _FakeResponses:
    def __init__(self, deltas):
        self.deltas, self.kwargs = deltas, None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        async def gen():
            yield _Ev("response.created")
            for d in self.deltas:
                yield _Ev("response.output_text.delta", d)
            yield _Ev("response.completed")
        return gen()


class _FakeOpenAI:
    def __init__(self, deltas):
        self.responses = _FakeResponses(deltas)


def test_openai_backend_uses_instructions_and_streams():
    client = _FakeOpenAI(["거기 비", " 와? / 오늘은", " 내가 있을게"])
    backend = OpenAIAPIBackend(model="gpt-test", client=client)
    r = run(react(backend, canon, spec, "hanbi", 5, "오늘 힘들었어"))
    kw = client.responses.kwargs
    assert "한비" in kw["instructions"]          # 시스템 카드는 instructions로
    assert "[기억해]" in kw["input"]             # 턴 리마인더는 입력 쪽
    assert kw["stream"] is True and kw["store"] is False
    assert [m.text for m in r.sent] == ["거기 비 와?", "오늘은 내가 있을게"]
    assert r.violations == []


def test_gemini_cli_parse_and_args():
    d = json.dumps({"type": "message", "role": "assistant", "content": "…응…", "delta": True})
    assert parse_gemini_json_line(d) == ("…응…", True, None)
    assert parse_gemini_json_line(json.dumps({"type": "message", "role": "user", "content": "x"})) == ("", False, None)
    assert parse_gemini_json_line(json.dumps({"type": "result", "response": "끝"})) == ("", False, "끝")
    args = GeminiCLIBackend(model="m")._args("SYSTEM", "PROMPT")
    assert args[:2] == ["gemini", "-p"] and "stream-json" in args
    assert "--yolo" not in args                       # 도구 자동 승인 안 함
    assert "SYSTEM" in args[2]                        # 기본: 카드를 프롬프트 앞에
    assert "SYSTEM" not in GeminiCLIBackend(system_md=True)._args("SYSTEM", "PROMPT")[2]


class _Chunk:
    def __init__(self, text):
        self.text = text


class _FakeGenAI:
    def __init__(self, parts):
        self.parts, self.kwargs = parts, None
        outer = self

        class _Models:
            async def generate_content_stream(self, **kw):
                outer.kwargs = kw
                async def gen():
                    for p in outer.parts:
                        yield _Chunk(p)
                return gen()

        class _Aio:
            models = _Models()

        self.aio = _Aio()


def test_gemini_api_uses_system_instruction():
    client = _FakeGenAI(["…지난주에 감기", " 걸렸다던 위드… / 다 나았어…?"])
    r = run(react(GeminiAPIBackend(model="g", client=client), canon, spec, "hiems", 5, "감기 다 나았어"))
    assert "히엠" in client.kwargs["config"]["system_instruction"]
    assert [m.text for m in r.sent] == ["…지난주에 감기 걸렸다던 위드…", "다 나았어…?"]
    assert r.violations == []
