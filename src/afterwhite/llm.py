"""LLM 백엔드. 같은 인터페이스로 갈아 끼운다.

- ClaudeCLIBackend: 로컬 개발·평가용. 본인 Claude 구독으로 로그인한 Claude Code의
  `claude -p`를 subprocess로 부른다. API 키가 필요 없다.
  주의: 본인 테스트 전용. 다른 사람이 쓰는 배포 데모를 이 경로로 돌리면 안 된다.
  배포 데모는 AnthropicAPIBackend로 바꾼다.
- CodexCLIBackend: 로컬 개발·평가용. ChatGPT 구독으로 로그인한 Codex CLI의
  `codex exec --json`을 부른다. 역시 본인 테스트 전용.
- GeminiCLIBackend: 로컬 개발·평가용. Google 계정으로 로그인한 Gemini CLI의
  `gemini -p --output-format stream-json`을 부른다. 역시 본인 테스트 전용.
- AgyCLIBackend: 로컬 개발·평가용. Antigravity CLI(`agy`)로 Google 계정 로그인. Gemini CLI 후속. 본인 테스트 전용.
- AnthropicAPIBackend: 배포·공정 비교용. ANTHROPIC_API_KEY 필요.
- GeminiAPIBackend: 배포·공정 비교용. GEMINI_API_KEY 필요. `system_instruction` 사용.
- OpenAIAPIBackend: 배포·공정 비교용. OPENAI_API_KEY 필요. Responses API의
  `instructions`로 시스템 카드를 넣는다(매 호출마다 다시 보내야 한다).
- FakeBackend: 테스트용. 정해진 문장을 토큰처럼 흘려보낸다.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import tempfile
from contextlib import aclosing
from dataclasses import dataclass
from typing import AsyncIterator, Callable, Protocol, TextIO


@dataclass(frozen=True)
class Usage:
    input_tokens: int  # 캐시에서 읽고 쓴 몫을 포함한다
    output_tokens: int
    cache_read: int = 0
    cache_write: int = 0


OnUsage = Callable[[Usage], None]


class Backend(Protocol):
    name: str

    def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        """텍스트 조각을 생성되는 대로 흘려보낸다.

        on_usage는 API 백엔드만 스트림 끝에 한 번 부른다. 안 부르면 사용량은 "알 수 없음"이다.
        값을 객체에 남기지 않아 백엔드 하나를 함께 써도 섞이지 않는다.
        """
        ...


async def _run_cli(args: list[str], env: dict, timeout: float, cwd: str | None = None,
                   raw_log: TextIO | None = None) -> AsyncIterator[str]:
    """CLI를 띄우고 stdout을 한 줄씩 흘려보낸다.

    - raw_log가 있으면 stdout 원문과 끝난 뒤 stderr를 그대로 적는다(파서 확인용).
    - 0이 아닌 코드로 끝나면 stderr 끝부분을 담아 예외를 낸다. 로그인 안 됨 같은 실패가
      빈 응답으로 묻히지 않게 한다.
    """
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=cwd, env=env,
        stdin=asyncio.subprocess.DEVNULL,  # 물려주면 CLI가 입력을 기다리느라 늦게 시작한다
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    assert proc.stdout is not None and proc.stderr is not None
    stderr_task = asyncio.ensure_future(proc.stderr.read())
    try:
        while True:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
            if not line:
                break
            text = line.decode("utf-8", "replace")
            if raw_log is not None:
                raw_log.write(text if text.endswith("\n") else text + "\n")
            yield text
        code = await asyncio.wait_for(proc.wait(), timeout=timeout)
        err = (await stderr_task).decode("utf-8", "replace")
        if raw_log is not None and err:
            raw_log.write(f"--- stderr (exit {code}) ---\n{err}")
        if code != 0:
            raise RuntimeError(f"{args[0]} 종료 코드 {code}: {err.strip()[-500:]}")
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        if not stderr_task.done():
            stderr_task.cancel()


class _CLIBase:
    """구독 로그인 CLI 백엔드의 공통 부분. 본인 테스트 전용."""

    binary: str
    timeout: float

    def __init__(self, model: str | None = None, timeout: float | None = None, binary: str | None = None,
                 raw_log: TextIO | None = None):
        self.model, self.raw_log = model, raw_log
        self.timeout = self.timeout if timeout is None else timeout
        self.binary = binary or self.binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None


STARTS_TEXT_BLOCK = re.compile(r'"content_block"\s*:\s*\{[^{}]*"type"\s*:\s*"text"')


class ClaudeCLIBackend(_CLIBase):
    """`claude -p --output-format stream-json --include-partial-messages`.

    - `--bare`는 쓰지 않는다. bare 모드는 구독 로그인을 쓰지 않고 API 키를 요구한다.
    - 도구는 모두 끈다. `--tools ""`는 기본 도구만 꺼서, 계정에 연결된 MCP 도구는
      `--strict-mcp-config`로 막는다. 멤버가 파일을 읽거나 명령을 실행할 일은 없다.
    - 프로세스를 매번 새로 띄우므로 지연 측정값에 CLI 시작 시간이 섞인다.
      지연 수치는 API 백엔드로 따로 잰다.
    """

    name = "claude-cli"

    binary, timeout = "claude", 120.0

    def _args(self, system: str, prompt: str) -> list[str]:
        args = [
            self.binary, "-p", prompt,
            "--system-prompt", system,
            "--output-format", "stream-json",
            "--include-partial-messages",
            "--verbose",
            "--tools", "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--setting-sources", "",
        ]
        if self.model:
            args += ["--model", self.model]
        return args

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}  # 구독 로그인 경로 강제
        got_partial = False
        async for line in _run_cli(self._args(system, prompt), env, self.timeout, raw_log=self.raw_log):
            if got_partial and STARTS_TEXT_BLOCK.search(line):
                return  # 답을 쓴 뒤 다시 생각해 고쳐 쓴 답. 이미 보낸 말에 이어 붙으면 같은 말이 두 번 나간다
            text, is_partial, final = parse_stream_json_line(line)
            if is_partial:
                got_partial = True
                yield text
            elif final is not None and not got_partial:
                yield final  # 부분 메시지가 없었으면 최종 결과를 통째로


def parse_stream_json_line(line: str) -> tuple[str, bool, str | None]:
    """stream-json 한 줄 → (조각 텍스트, 부분 메시지인가, 최종 결과 텍스트)."""
    line = line.strip()
    if not line:
        return "", False, None
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        return "", False, None
    if ev.get("type") == "stream_event":
        inner = ev.get("event", {})
        delta = inner.get("delta", {})
        if inner.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
            return delta.get("text", ""), True, None
        return "", False, None
    if ev.get("type") == "result":
        if ev.get("is_error"):
            raise RuntimeError(f"claude -p 실패: {ev.get('result')}")
        return "", False, ev.get("result", "")
    return "", False, None


class CodexCLIBackend(_CLIBase):
    """`codex exec --json` (ChatGPT 로그인).

    - Codex에는 시스템 프롬프트 옵션이 없어서 시스템 카드를 프롬프트 앞에 붙인다.
      Claude 쪽과 조건이 완전히 같지 않다는 점을 비교 결과에 적는다.
    - 토큰 단위 스트림이 아니라 메시지가 완성된 뒤 한 번에 온다(`item.completed`).
      그래서 첫 메시지 지연은 Claude CLI와 직접 비교하지 않는다.
    - 빈 임시 폴더에서 읽기 전용 샌드박스로 돌려 저장소 파일을 건드리지 않게 한다.
    """

    name = "codex-cli"

    binary, timeout = "codex", 180.0

    def _args(self, system: str, prompt: str, workdir: str) -> list[str]:
        full = (
            "[지시] 아래 캐릭터 설정대로 대사만 쓴다. 파일을 읽거나 명령을 실행하지 않는다.\n\n"
            f"{system}\n\n---\n\n{prompt}"
        )
        args = [self.binary, "exec", "--json", "--skip-git-repo-check", "--ephemeral", "-C", workdir]
        if self.model:
            args += ["-m", self.model]
        return args + [full]

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}  # ChatGPT 로그인 경로 강제
        with tempfile.TemporaryDirectory() as workdir:
            async for line in _run_cli(self._args(system, prompt, workdir), env, self.timeout,
                                       raw_log=self.raw_log):
                text = parse_codex_json_line(line)
                if text:
                    yield text


def parse_codex_json_line(line: str) -> str:
    """codex exec --json 한 줄 → 완성된 에이전트 메시지 텍스트(없으면 빈 문자열)."""
    try:
        ev = json.loads(line.strip() or "{}")
    except json.JSONDecodeError:
        return ""
    if ev.get("type") in ("turn.failed", "error"):
        raise RuntimeError(f"codex exec 실패: {ev}")
    item = ev.get("item") or {}
    if ev.get("type") == "item.completed" and item.get("type") == "agent_message":
        return item.get("text", "")
    return ""


class GeminiCLIBackend:
    """`gemini -p --output-format stream-json` (Google 계정 로그인).

    - 시스템 프롬프트: 기본은 카드를 프롬프트 앞에 붙인다(Codex와 같은 조건).
      `system_md=True`면 카드를 임시 파일로 써서 GEMINI_SYSTEM_MD로 넘긴다.
      CLI 버전에 따라 동작이 다를 수 있어 실험용으로 둔다.
    - 빈 임시 폴더에서 돌려 저장소 파일을 읽지 않게 한다. 도구 자동 승인(--yolo)은 쓰지 않는다.
    """

    name = "gemini-cli"

    def __init__(self, model: str | None = None, timeout: float = 180.0, binary: str = "gemini",
                 system_md: bool = False, raw_log: TextIO | None = None):
        self.model = model
        self.timeout = timeout
        self.binary = binary
        self.system_md = system_md
        self.raw_log = raw_log

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def _args(self, system: str, prompt: str) -> list[str]:
        full = prompt if self.system_md else (
            "[지시] 아래 캐릭터 설정대로 대사만 쓴다. 파일을 읽거나 도구를 쓰지 않는다.\n\n"
            f"{system}\n\n---\n\n{prompt}"
        )
        args = [self.binary, "-p", full, "--output-format", "stream-json"]
        if self.model:
            args += ["-m", self.model]
        return args

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}  # 계정 로그인 강제
        with tempfile.TemporaryDirectory() as workdir:
            if self.system_md:
                path = os.path.join(workdir, "system.md")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(system)
                env["GEMINI_SYSTEM_MD"] = path
            got_delta = False
            async for line in _run_cli(self._args(system, prompt), env, self.timeout, cwd=workdir,
                                       raw_log=self.raw_log):
                text, is_delta, final = parse_gemini_json_line(line)
                if text and (is_delta or not got_delta):
                    got_delta = got_delta or is_delta
                    yield text
                elif final and not got_delta:
                    yield final


def parse_gemini_json_line(line: str) -> tuple[str, bool, str | None]:
    """gemini stream-json 한 줄 → (어시스턴트 텍스트, 조각인가, 최종 응답).

    문서에는 이벤트 종류(init, message, tool_use, tool_result, error, result)만 있고
    필드 이름은 버전마다 다를 수 있어 너그럽게 읽는다.
    """
    try:
        ev = json.loads(line.strip() or "{}")
    except json.JSONDecodeError:
        return "", False, None
    etype = ev.get("type")
    if etype == "error":
        raise RuntimeError(f"gemini 실패: {ev}")
    if etype == "message" and ev.get("role") in ("assistant", "model"):
        content = ev.get("content")
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        return content or "", bool(ev.get("delta")), None
    if etype == "result":
        return "", False, ev.get("response") or None
    return "", False, None


class AgyCLIBackend(_CLIBase):
    """`agy --print --output-format stream-json` (Antigravity CLI, Google 계정 로그인).

    Gemini CLI의 개인 계정 로그인이 끝나 이쪽으로 옮겼다. 본인 테스트 전용.
    - 시스템 프롬프트 옵션이 없어서 카드를 프롬프트 앞에 붙인다(Codex와 같은 조건).
    - 도구 목록을 끄는 옵션이 없다. 빈 임시 폴더에서 --sandbox로 돌리고, 슬래시 명령·스킬
      확장을 끄고, 권한 자동 승인은 쓰지 않는다.
    - 조각은 step_type이 agent_response인 step_update의 text_delta(ACTIVE 상태)로 온다.
    """

    name = "agy-cli"

    binary, timeout = "agy", 180.0

    def _args(self, system: str, prompt: str) -> list[str]:
        full = (
            "[지시] 아래 캐릭터 설정대로 대사만 쓴다. 파일을 읽거나 도구를 쓰지 않는다.\n\n"
            f"{system}\n\n---\n\n{prompt}"
        )
        args = [self.binary, "--print", full, "--output-format", "stream-json",
                "--sandbox", "--disable-slash-commands"]
        if self.model:
            args += ["--model", self.model]
        return args

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
        with tempfile.TemporaryDirectory() as workdir:
            got_delta = False
            async for line in _run_cli(self._args(system, prompt), env, self.timeout, cwd=workdir,
                                       raw_log=self.raw_log):
                text, final = parse_agy_json_line(line)
                if text:
                    got_delta = True
                    yield text
                elif final and not got_delta:
                    yield final.strip()


def parse_agy_json_line(line: str) -> tuple[str, str | None]:
    """agy stream-json 한 줄 → (응답 조각, 최종 응답).

    조각은 agent_response step의 ACTIVE 상태 text_delta만 쓴다. 끝날 때 오는 DONE의 "\n"은 버린다.
    result의 status가 SUCCESS가 아니면 예외.
    """
    try:
        ev = json.loads(line.strip() or "{}")
    except json.JSONDecodeError:
        return "", None
    kind = ev.get("event")
    if kind == "step_update":
        u = ev.get("step_update") or {}
        if u.get("step_type") == "agent_response" and u.get("state") == "ACTIVE":
            return u.get("text_delta") or "", None
    elif kind == "result":
        r = ev.get("result") or {}
        if r.get("status") != "SUCCESS":
            raise RuntimeError(f"agy 실패: {r}")
        return "", r.get("response", "")
    return "", None


OUTPUT_MAX = 2000  # 대사는 짧지만 기억 추출 응답에는 400자 요약과 claim이 함께 온다. 잘리면 둘 다 저장되지 않는다

# 생각이 기본으로 켜진 모델과 끄는 값. 생각 토큰도 max_tokens에 들어가 답장이 잘리고 첫 조각이 늦는다.
# shortcut: 표에 없는 모델은 기본값대로 둔다. 생각을 끌 수 없는 모델(Opus 5.5, Fable)을 쓰게 되면 max_tokens를 올린다
THINKING_OFF = {"claude-sonnet-5-5": {"type": "between_tools"}, "claude-haiku-5-5": {"type": "disabled"}}


class AnthropicAPIBackend:
    name = "anthropic-api"

    def __init__(self, model: str, max_tokens: int = OUTPUT_MAX, client=None):
        if client is None:
            import anthropic  # 선택 의존성
            client = anthropic.AsyncAnthropic()
        self.client = client
        self.model = model
        self.max_tokens = max_tokens

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        thinking = THINKING_OFF.get(self.model)
        async with self.client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            # 카드의 고정부(fixed_len까지)만 프롬프트 캐시에 올린다. 검색이 바꾸는 사실은 캐시 뒤에 붙는다
            system=_system_blocks(system),
            messages=[{"role": "user", "content": prompt}],
            **({"thinking": thinking} if thinking else {}),
        ) as s:
            async for text in s.text_stream:
                yield text
            if on_usage:
                u = (await s.get_final_message()).usage
                # input_tokens에는 캐시에 쓰고 읽은 몫이 빠져 있다
                write, read = u.cache_creation_input_tokens or 0, u.cache_read_input_tokens or 0
                on_usage(Usage(u.input_tokens + write + read, u.output_tokens, cache_read=read, cache_write=write))


def _system_blocks(system: str) -> list[dict]:
    cached = {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
    fixed = getattr(system, "fixed_len", None)  # persona.Card가 아니면 통째로 캐시
    if fixed is None or fixed >= len(system):
        return [cached]
    return [{**cached, "text": system[:fixed]}, {"type": "text", "text": system[fixed:]}]


# GPT의 생각을 가장 짧게. 생각 토큰도 출력 상한에 들어간다. gpt-6.2-sol은 none을 거절한다(2026-12-27 공식 문서).
OPENAI_REASONING = {"gpt-6.2-sol": {"effort": "low"}, "gpt-6-luna": {"effort": "none"}}


class OpenAIAPIBackend:
    """OpenAI Responses API 스트리밍.

    `instructions`는 이전 응답으로 이어지지 않으므로 매 호출에 시스템 카드를 넣는다.
    우리 구조(매 반응마다 카드 + 턴 리마인더)와 그대로 맞는다.
    """

    name = "openai-api"

    def __init__(self, model: str, max_output_tokens: int = OUTPUT_MAX, client=None):
        if client is None:
            import openai  # 선택 의존성
            client = openai.AsyncOpenAI()
        self.client = client
        self.model = model
        self.max_output_tokens = max_output_tokens

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        reasoning = OPENAI_REASONING.get(self.model)
        events = await self.client.responses.create(
            model=self.model,
            instructions=system,
            input=prompt,
            max_output_tokens=self.max_output_tokens,
            stream=True,
            store=False,  # 위드 답장이 들어가므로 서버에 남기지 않는다
            **({"reasoning": reasoning} if reasoning else {}),
        )
        async for ev in events:
            etype = getattr(ev, "type", None)
            if etype == "response.output_text.delta":
                yield ev.delta
            elif etype in ("response.failed", "error"):
                raise RuntimeError(f"OpenAI 응답 실패: {ev}")
            elif etype in ("response.completed", "response.incomplete"):  # 길이 상한에 걸려도 과금된다
                u = getattr(getattr(ev, "response", None), "usage", None)
                if u and on_usage:
                    on_usage(Usage(u.input_tokens, u.output_tokens))


class GeminiAPIBackend:
    """google-genai SDK 비동기 스트리밍. 시스템 카드는 system_instruction으로."""

    name = "gemini-api"

    def __init__(self, model: str, max_output_tokens: int = OUTPUT_MAX, client=None):
        if client is None:
            from google import genai  # 선택 의존성
            client = genai.Client()   # GEMINI_API_KEY
        self.client = client
        self.model = model
        self.max_output_tokens = max_output_tokens

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        config = {"system_instruction": system, "max_output_tokens": self.max_output_tokens}
        stream = await self.client.aio.models.generate_content_stream(
            model=self.model, contents=prompt, config=config,
        )
        usage = None
        async for chunk in stream:
            usage = getattr(chunk, "usage_metadata", None) or usage  # 누적값이라 마지막 것만 쓴다
            text = getattr(chunk, "text", None)
            if text:
                yield text
        if usage and on_usage:
            out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)  # 생각 토큰도 출력 과금
            on_usage(Usage(usage.prompt_token_count or 0, out))


async def complete(backend: Backend, system: str, prompt: str) -> str:
    """스트림을 끝까지 모은 전체 답."""
    return "".join([chunk async for chunk in backend.stream(system, prompt)])


def json_object(text: str) -> dict:
    """모델 답에서 JSON 객체 하나를 읽는다. 코드 울타리는 벗긴다. 못 읽으면 ValueError."""
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


# 배포·비교용 API 백엔드. 구독 로그인 CLI 백엔드는 넣지 않는다.
API_BACKENDS: dict[str, type] = {"anthropic": AnthropicAPIBackend, "openai": OpenAIAPIBackend,
                                 "gemini-api": GeminiAPIBackend}


class Meter:
    """백엔드를 감싸 사용량과 생성 원문을 모은다. take()를 부를 때까지의 호출이 한 묶음이다."""

    def __init__(self, backend: Backend):
        self.backend, self.name = backend, backend.name
        self._reset()

    def _reset(self) -> None:
        self.calls, self.usages, self.chunks = 0, [], []

    def take(self) -> tuple[int, int] | None:
        """(입력, 출력) 토큰을 돌려주고 비운다. 사용량을 안 알린 호출이 있으면 None(알 수 없음)."""
        calls, usages = self.calls, self.usages
        self._reset()
        if len(usages) != calls:
            return None
        return sum(u.input_tokens for u in usages), sum(u.output_tokens for u in usages)

    @property
    def text(self) -> str:
        return "".join(self.chunks)

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        self.calls += 1

        def record(usage: Usage) -> None:
            self.usages.append(usage)
            if on_usage:
                on_usage(usage)

        # 중간에 닫으면 안쪽 스트림(API 연결)도 바로 닫는다
        async with aclosing(self.backend.stream(system, prompt, on_usage=record)) as chunks:
            async for chunk in chunks:
                self.chunks.append(chunk)
                yield chunk


class FakeBackend:
    name = "fake"

    def __init__(self, reply: str, chunk: int = 3, delay: float = 0.0):
        self.reply, self.chunk, self.delay = reply, chunk, delay
        self.calls: list[tuple[str, str]] = []

    async def stream(self, system: str, prompt: str, on_usage: OnUsage | None = None) -> AsyncIterator[str]:
        self.calls.append((system, prompt))
        for i in range(0, len(self.reply), self.chunk):
            if self.delay:
                await asyncio.sleep(self.delay)
            yield self.reply[i:i + self.chunk]
