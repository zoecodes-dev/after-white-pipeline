"""원문 패턴 집계. 픽스처 문장은 모두 새로 쓴 것이다(원문 아님)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def agg():
    spec = importlib.util.spec_from_file_location("aggregate_patterns", ROOT / "scripts" / "aggregate_patterns.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RECORDS = [
    {"group": "G", "member": "가", "msgs": [["", "안녕 ㅋㅋ"], ["", "밥 먹었어요"], ["", "연습 간다"]]},
    {"group": "G", "member": "가", "msgs": [["", "달나라 끝까지 간다"], ["", "ㅠㅠ"]]},
    {"group": "G", "member": "가+나", "msgs": [["", "가: 오늘 덥다 ㅋㅋ"], ["", "ㄴ 나: 그치"], ["", "가: 응"], ["", "가: 물 마셔"]]},
]


def test_counts_messages_per_post(agg):
    assert agg.aggregate(RECORDS, lore_words=["달나라"])["msgs_per_post"]["p50"] == 3


def test_rates_are_over_all_messages(agg):
    a = agg.aggregate(RECORDS, lore_words=["달나라"])
    assert a["laugh_rate"] == pytest.approx(2 / 9)
    assert a["cry_rate"] == pytest.approx(1 / 9)
    assert a["lore_rate"] == pytest.approx(1 / 9)
    assert a["joint_rate"] == pytest.approx(1 / 3)


def test_speaker_prefix_is_not_counted_as_text(agg):
    # '가: 응'은 화자 표시를 떼면 1글자
    a = agg.aggregate([RECORDS[2]], lore_words=[])
    assert a["msg_len"]["p50"] <= 5


def test_ending_shares_sum_to_one(agg):
    e = agg.aggregate(RECORDS, lore_words=[])["ending"]
    assert set(e) == {"jondaet", "banmal", "neutral"}
    assert sum(e.values()) == pytest.approx(1)


def test_markdown_never_contains_message_text(agg):
    md = agg.render_markdown({"G": agg.aggregate(RECORDS, lore_words=["달나라"])})
    for r in RECORDS:
        for _, text in r["msgs"]:
            if len(text) > 2:
                assert text not in md
    assert "G" in md


def test_records_without_messages_are_skipped(agg):
    a = agg.aggregate(RECORDS + [{"group": "G", "member": "가", "kind": "결산"}], lore_words=[])
    assert a["posts"] == 3
