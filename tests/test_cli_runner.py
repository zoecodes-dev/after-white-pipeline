"""CLI 백엔드 공통 실행부: 원문 기록과 실패 노출."""
import asyncio
import io
import json
import os
import stat

import pytest

from afterwhite.llm import ClaudeCLIBackend, CodexCLIBackend


def _fake_cli(tmp_path, stdout_lines: list[str], stderr: str = "", code: int = 0) -> str:
    out = tmp_path / "out.txt"
    out.write_text("".join(l + "\n" for l in stdout_lines), encoding="utf-8")
    path = tmp_path / "fakecli"
    path.write_text(f"#!/bin/sh\ncat '{out}'\nprintf '%s' '{stderr}' >&2\nexit {code}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


async def _collect(backend) -> str:
    return "".join([t async for t in backend.stream("카드", "답장")])


def test_raw_log_keeps_every_stdout_line_and_stderr(tmp_path):
    lines = [
        json.dumps({"type": "system", "subtype": "init"}),
        json.dumps({"type": "stream_event", "event": {"type": "content_block_delta",
                                                      "delta": {"type": "text_delta", "text": "안녕"}}}),
        json.dumps({"type": "result", "result": "안녕", "is_error": False}),
    ]
    log = io.StringIO()
    b = ClaudeCLIBackend(binary=_fake_cli(tmp_path, lines, stderr="경고"), raw_log=log)
    assert asyncio.run(_collect(b)) == "안녕"
    raw = log.getvalue()
    for l in lines:
        assert l in raw
    assert "경고" in raw


def test_cli_does_not_wait_on_our_stdin(tmp_path):
    """열린 표준 입력을 물려주면 claude -p가 입력을 기다린 뒤에야 시작한다."""
    path = tmp_path / "fakecli"
    path.write_text("""#!/bin/sh\nread x && got=입력 || got=없음\nprintf '{"type":"result","result":"%s"}\\n' "$got"\n""",
                    encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    r, w = os.pipe()
    os.write(w, b"line\n")
    saved = os.dup(0)
    try:
        os.dup2(r, 0)
        assert asyncio.run(_collect(ClaudeCLIBackend(binary=str(path)))) == "없음"
    finally:
        os.dup2(saved, 0)
        for fd in (saved, r, w):
            os.close(fd)


def test_nonzero_exit_raises_with_stderr(tmp_path):
    b = CodexCLIBackend(binary=_fake_cli(tmp_path, [], stderr="Not logged in", code=1))
    with pytest.raises(RuntimeError, match="Not logged in"):
        asyncio.run(_collect(b))


def test_claude_parser_on_real_output():
    """claude CLI 2.1.x 실제 출력(2026-12-07, love_01). thinking 조각은 빼고 text만 모은다."""
    from pathlib import Path
    from afterwhite.llm import parse_stream_json_line
    lines = (Path(__file__).parent / "fixtures" / "claude_stream_love01.jsonl").read_text(encoding="utf-8").splitlines()
    parts, final = [], None
    for l in lines:
        text, partial, fin = parse_stream_json_line(l)
        if partial:
            parts.append(text)
        if fin is not None:
            final = fin
    assert parts and final
    assert "".join(parts).strip() == final.strip()


def test_codex_parser_on_real_output():
    """codex exec --json 실제 출력(2026-12-07, love_01). 메시지는 item.completed 한 번에 온다."""
    from pathlib import Path
    from afterwhite.llm import parse_codex_json_line
    lines = (Path(__file__).parent / "fixtures" / "codex_exec_love01.jsonl").read_text(encoding="utf-8").splitlines()
    texts = [t for t in map(parse_codex_json_line, lines) if t]
    assert len(texts) == 1
    assert texts[0].startswith("위드님, 소매는")


def _agy_lines():
    from pathlib import Path
    return (Path(__file__).parent / "fixtures" / "agy_stream_hello.jsonl").read_text(encoding="utf-8").splitlines()


def test_agy_parser_on_real_output():
    """agy --print --output-format stream-json 실제 출력(2026-12-07). 조각은 ACTIVE 상태의 text_delta."""
    from afterwhite.llm import parse_agy_json_line
    parts, final = [], None
    for l in _agy_lines():
        text, fin = parse_agy_json_line(l)
        if text:
            parts.append(text)
        if fin is not None:
            final = fin
    assert "".join(parts) == "안녕하세요, 오늘 어떤 도움이 필요하신가요?"
    assert final.strip() == "".join(parts)


def test_agy_parser_raises_on_failed_result():
    from afterwhite.llm import parse_agy_json_line
    bad = json.dumps({"event": "result", "result": {"status": "ERROR", "response": ""}})
    with pytest.raises(RuntimeError):
        parse_agy_json_line(bad)


def test_agy_backend_streams_fake_cli(tmp_path):
    from afterwhite.llm import AgyCLIBackend
    b = AgyCLIBackend(binary=_fake_cli(tmp_path, _agy_lines()))
    assert asyncio.run(_collect(b)) == "안녕하세요, 오늘 어떤 도움이 필요하신가요?"


def test_agy_args_limit_tools():
    """agy는 도구를 끌 수 없어서 샌드박스와 슬래시 명령 끄기로 범위를 줄인다."""
    from afterwhite.llm import AgyCLIBackend
    args = AgyCLIBackend()._args("카드", "/help")
    assert "--sandbox" in args and "--disable-slash-commands" in args


def test_claude_cli_sends_only_the_first_answer_when_the_model_writes_twice(monkeypatch):
    """답을 쓴 뒤 더 생각하고 고쳐 쓴 답이 이어 붙어, 같은 말이 두 번 나갔다."""
    import asyncio
    import json

    from afterwhite import llm

    def event(inner):
        return json.dumps({"type": "stream_event", "event": inner})

    def text(s):
        return [event({"type": "content_block_start", "content_block": {"type": "text", "text": ""}}),
                event({"type": "content_block_delta", "delta": {"type": "text_delta", "text": s}}),
                event({"type": "content_block_stop"})]

    async def fake(*args, **kwargs):
        for line in [event({"type": "content_block_start", "content_block": {"type": "thinking"}}), *text("맞구나 / 뭐부터 해?"),
                     event({"type": "content_block_start", "content_block": {"type": "thinking"}}), *text("아 맞았어요"),
                     json.dumps({"type": "result", "result": "아 맞았어요"})]:
            yield line

    monkeypatch.setattr(llm, "_run_cli", fake)

    async def collect():
        return [c async for c in llm.ClaudeCLIBackend("m").stream("s", "p")]

    assert asyncio.run(collect()) == ["맞구나 / 뭐부터 해?"]
