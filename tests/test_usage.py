"""백엔드 토큰 사용량 보고 시험. 가짜 client를 주입하고 실제 API는 부르지 않는다."""
import asyncio
import inspect
from types import SimpleNamespace as NS

import pytest

from afterwhite import llm
from afterwhite.persona import Card
from afterwhite.llm import AnthropicAPIBackend, FakeBackend, GeminiAPIBackend, OpenAIAPIBackend, Usage


async def agen(*items):
    for item in items:
        yield item


def run(backend):
    got = []

    async def go():
        return "".join([t async for t in backend.stream("카드", "답장", got.append)])

    return asyncio.run(go()), got


def openai_client(*events):
    async def create(**kwargs):
        return agen(*events)

    return NS(responses=NS(create=create))


def gemini_client(*chunks):
    async def generate_content_stream(**kwargs):
        return agen(*chunks)

    return NS(aio=NS(models=NS(generate_content_stream=generate_content_stream)))


def anthropic_client(usage, sent=None):
    class Stream:
        text_stream = None

        async def __aenter__(self):
            self.text_stream = agen("안", "녕")
            return self

        async def __aexit__(self, *exc):
            return False

        async def get_final_message(self):
            return NS(usage=usage)

    def stream(**kwargs):
        if sent is not None:
            sent.update(kwargs)
        return Stream()

    return NS(messages=NS(stream=stream))


def test_every_backend_accepts_on_usage():
    backends = [c for name, c in vars(llm).items() if name.endswith("Backend") and name != "Backend"]
    assert len(backends) == 8
    for cls in backends:
        assert inspect.signature(cls.stream).parameters["on_usage"].default is None, cls.__name__


def test_openai_reports_usage_once_at_the_end():
    done = NS(type="response.completed", response=NS(usage=NS(input_tokens=11, output_tokens=3)))
    backend = OpenAIAPIBackend("m", client=openai_client(NS(type="response.output_text.delta", delta="안녕"), done))
    assert run(backend) == ("안녕", [Usage(11, 3)])


def test_anthropic_counts_cached_input_too():
    usage = NS(input_tokens=5, output_tokens=2, cache_creation_input_tokens=None, cache_read_input_tokens=100)
    assert run(AnthropicAPIBackend("m", client=anthropic_client(usage))) == ("안녕", [Usage(105, 2, cache_read=100)])


def test_anthropic_reports_cache_writes_separately():
    usage = NS(input_tokens=5, output_tokens=2, cache_creation_input_tokens=40, cache_read_input_tokens=None)
    assert run(AnthropicAPIBackend("m", client=anthropic_client(usage)))[1] == [Usage(45, 2, cache_write=40)]


def test_anthropic_caches_only_the_fixed_part_of_a_card():
    sent = {}
    usage = NS(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    card = Card("고정부\n가변부", fixed_len=3)
    asyncio.run(anext_all(AnthropicAPIBackend("m", client=anthropic_client(usage, sent)).stream(card, "답장")))
    first, second = sent["system"]
    assert first == {"type": "text", "text": "고정부", "cache_control": {"type": "ephemeral"}}
    assert second == {"type": "text", "text": "\n가변부"}


def test_anthropic_caches_a_plain_string_whole():
    sent = {}
    usage = NS(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    asyncio.run(anext_all(AnthropicAPIBackend("m", client=anthropic_client(usage, sent)).stream("카드", "답장")))
    assert sent["system"] == [{"type": "text", "text": "카드", "cache_control": {"type": "ephemeral"}}]


@pytest.mark.parametrize("model,thinking", [
    ("claude-sonnet-5-5", {"type": "between_tools"}),  # 이 모델은 disabled를 400으로 거절한다
    ("claude-haiku-5-5", {"type": "disabled"}),
    ("claude-opus-5-5", None),  # 끌 수 없는 모델에는 보내지 않는다(보내면 400)
    ("claude-haiku-4-5", None),  # 원래 생각하지 않는 모델
])
def test_anthropic_turns_thinking_off_where_the_model_allows(model, thinking):
    """생각 토큰도 max_tokens에 들어가 답장이 잘린다."""
    sent = {}
    usage = NS(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    run(AnthropicAPIBackend(model, client=anthropic_client(usage, sent)))
    assert sent.get("thinking") == thinking
    assert ("thinking" in sent) == (thinking is not None)


async def anext_all(stream):
    return [t async for t in stream]


def test_gemini_reports_the_last_cumulative_count():
    def chunk(text, out, thoughts=None):
        return NS(text=text, usage_metadata=NS(prompt_token_count=7, candidates_token_count=out,
                                               thoughts_token_count=thoughts))

    backend = GeminiAPIBackend("m", client=gemini_client(chunk("안", 1), chunk("녕", 2, 4)))
    assert run(backend) == ("안녕", [Usage(7, 6)])


def test_missing_usage_stays_unknown():
    openai = OpenAIAPIBackend("m", client=openai_client(NS(type="response.completed")))
    gemini = GeminiAPIBackend("m", client=gemini_client(NS(text="안녕")))
    assert run(openai) == ("", [])
    assert run(gemini) == ("안녕", [])
    assert run(FakeBackend("안녕")) == ("안녕", [])


def test_claude_cli_loads_no_tools_or_mcp_servers():
    """--tools ""는 기본 도구만 끈다. MCP까지 막지 않으면 연결된 도구 정의가 호출마다 실린다."""
    from afterwhite.llm import ClaudeCLIBackend

    args = ClaudeCLIBackend("sonnet")._args("카드", "답장")
    assert args[args.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in args and "--mcp-config" not in args


def test_api_answers_have_room_for_the_memory_summary():
    """기억 추출 응답에 400자 요약과 claim이 함께 온다. 잘리면 기억도 요약도 저장되지 않는다."""
    from afterwhite.llm import AnthropicAPIBackend, GeminiAPIBackend, OpenAIAPIBackend
    assert AnthropicAPIBackend("m", client=object()).max_tokens >= 1000
    for backend in (OpenAIAPIBackend, GeminiAPIBackend):
        assert backend("m", client=object()).max_output_tokens >= 1000


@pytest.mark.parametrize("model, reasoning", [
    ("gpt-6.2-sol", {"effort": "low"}),   # 이 모델은 none을 거절한다
    ("gpt-6-luna", {"effort": "none"}),
    ("gpt-test", None),
])
def test_openai_reasoning_is_kept_short(model, reasoning):
    """생각 토큰도 출력 상한에 들어가 답이 비거나 잘린다."""
    import asyncio
    from types import SimpleNamespace

    from afterwhite.llm import OpenAIAPIBackend
    sent = {}

    async def create(**kwargs):
        sent.update(kwargs)

        async def events():
            yield SimpleNamespace(type="response.output_text.delta", delta="응")
        return events()

    backend = OpenAIAPIBackend(model, client=SimpleNamespace(responses=SimpleNamespace(create=create)))

    async def go():
        return [c async for c in backend.stream("s", "p")]

    assert asyncio.run(go()) == ["응"] and sent.get("reasoning") == reasoning
