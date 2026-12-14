import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
module_spec = importlib.util.spec_from_file_location("measure_recall", ROOT / "scripts" / "measure_recall.py")
measure = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(measure)


def test_score_counts_found_noise_and_quiet():
    # 기억 4개와 답장의 유사도. 0번이 정답인 답장, 정답 없는 답장
    rows = [([0.7, 0.6, 0.58, 0.57], 0), ([0.56, 0.4, 0.4, 0.4], None)]
    assert measure.score(rows, 0.55) == {"found": 1, "answerable": 1, "noise": 3, "quiet": 0, "silent": 1}
    assert measure.score(rows, 0.65) == {"found": 1, "answerable": 1, "noise": 0, "quiet": 1, "silent": 1}


def test_score_keeps_only_the_top_three():
    assert measure.score([([0.6, 0.9, 0.8, 0.7], 0)], 0.5) == {
        "found": 0, "answerable": 1, "noise": 3, "quiet": 0, "silent": 0}


def test_cases_point_at_real_memories():
    for memories, queries in measure.FANS:
        assert all(expected is None or 0 <= expected < len(memories) for _, expected in queries)
