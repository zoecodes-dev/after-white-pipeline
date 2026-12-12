"""예시 은행이 원문과 겹치는지 본다. 원문은 출력하지 않고 예시 id와 점수만 낸다.

    AFTER_WHITE_RAW=~/after-white-raw/bubble python scripts/check_against_raw.py

원문 폴더가 없으면(CI 등) 건너뛴다. 겹친 예시가 있으면 1로 끝난다.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from afterwhite.checks import split_messages  # noqa: E402
from afterwhite.examples import Example, load_bank, similarity  # noqa: E402

# ponytail: 반복 검사(0.6)보다 낮게 잡아 비슷한 표현까지 넓게 거른다. 오탐이 많으면 올린다
OVERLAP_THRESHOLD = 0.5
# "아" "ㅋㅋ" "괜찮아"처럼 누구나 쓰는 아주 짧은 조각은 베낀 것으로 보지 않는다
MIN_FRAGMENT = 4


def find_overlaps(examples: list[Example], raw_texts: list[str],
                  threshold: float = OVERLAP_THRESHOLD) -> list[tuple[str, float]]:
    out = []
    for e in examples:
        mine = [m for m in split_messages(e.text) if len(m.strip()) >= MIN_FRAGMENT]
        best = max((similarity(m, r) for m in mine for r in raw_texts), default=0.0)
        if best >= threshold:
            out.append((e.id, round(best, 2)))
    return out


def _raw_texts(raw: Path) -> list[str]:
    texts = []
    for f in sorted(raw.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                texts += [t for _, t in json.loads(line).get("msgs", [])]
    return texts


def main(bank_dir: Path = ROOT / "seed" / "examples") -> int:
    raw = Path(os.environ.get("AFTER_WHITE_RAW", Path.home() / "after-white-raw" / "bubble")).expanduser()
    if not raw.is_dir():
        print("원문 없음, 건너뜀")
        return 0
    examples = [e for es in load_bank(bank_dir).values() for e in es]
    hits = find_overlaps(examples, _raw_texts(raw))
    for example_id, score in hits:
        print(f"{example_id}\t{score}")
    print(f"예시 {len(examples)}개 중 겹침 {len(hits)}개")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
