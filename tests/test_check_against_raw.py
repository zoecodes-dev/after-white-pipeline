"""예시와 원문 대조. 가짜 원문은 새로 쓴 문장이다."""
import importlib.util
import json
from pathlib import Path

import pytest

from afterwhite.examples import Example

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("check_against_raw", ROOT / "scripts" / "check_against_raw.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def e(i, text):
    return Example(f"otum-{i:04d}", "otum", text, {"time": "midday", "event": "idle", "fan_reply": "none", "layer": "surface"})


RAW = ["가짜 원문 연습 끝나고 붕어빵 사 먹었다", "가짜 원문 오늘 바람이 너무 분다"]


def test_near_copy_is_caught(mod):
    got = mod.find_overlaps([e(1, "연습 끝나고 붕어빵 사 먹었다 ㅋㅋ"), e(2, "숙소 불 끄고 누웠어")], RAW)
    assert [i for i, _ in got] == ["otum-0001"]


def test_output_never_contains_raw_text(mod, tmp_path, monkeypatch, capsys):
    (tmp_path / "x.jsonl").write_text(json.dumps({"group": "G", "member": "가", "msgs": [["", RAW[0]]]}, ensure_ascii=False) + "\n", encoding="utf-8")
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "otum.json").write_text(json.dumps([{"id": "otum-0001", "text": "연습 끝나고 붕어빵 사 먹었다", "tags": {"time": "midday", "event": "idle", "fan_reply": "none", "layer": "surface"}}], ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("AFTER_WHITE_RAW", str(tmp_path))
    assert mod.main(bank) == 1
    out = capsys.readouterr().out
    assert "otum-0001" in out and "붕어빵" not in out


def test_missing_raw_dir_skips(mod, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AFTER_WHITE_RAW", str(tmp_path / "none"))
    assert mod.main(ROOT / "seed" / "examples") == 0
    assert "건너뜀" in capsys.readouterr().out


def test_tiny_fragments_everyone_uses_are_not_overlaps(mod):
    """'아' 'ㅋㅋ' '괜찮아' 같은 세 글자 이하 조각은 누구나 쓰는 말이라 겹침으로 보지 않는다."""
    raw = ["아", "ㅋㅋ", "괜찮아", "가짜 원문 연습 끝나고 붕어빵 사 먹었다"]
    got = mod.find_overlaps([e(1, "아 / ㅋㅋ / 괜찮아 / 숙소 불 끄고 누웠어"), e(2, "아 / 연습 끝나고 붕어빵 사 먹었다")], raw)
    assert [i for i, _ in got] == ["otum-0002"]
