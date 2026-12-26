"""버블 원문에서 말투 패턴을 숫자로만 뽑는다.

원문은 저장소 밖(AFTER_WHITE_RAW, 기본 ~/after-white-raw/bubble)에 있다.
출력(docs/bubble-patterns.md)에는 숫자와 분류만 쓰고 문장은 쓰지 않는다.

    python scripts/aggregate_patterns.py
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from afterwhite.checks import register_of  # noqa: E402

# 버추얼 그룹 세계관 낱말. 다른 그룹에는 해당 없음
LORE_WORDS = os.environ.get("AFTER_WHITE_LORE_WORDS", "").split()  # 세계관 낱말, 띄어쓰기로 구분
# shortcut: 한두 글자 화자 표시만 뗀다. 본문이 '아: …'로 시작하면 같이 떨어진다. 드물어서 둔다.
SPEAKER = re.compile(r"^(ㄴ\s*)?[^\s:]{1,6}:\s*")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")


def _text(record: dict, raw: str) -> str:
    return SPEAKER.sub("", raw.strip()) if "+" in record["member"] else raw.strip()


def _pct(values: list[float]) -> dict:
    if len(values) < 2:
        v = values[0] if values else 0
        return {"p25": v, "p50": v, "p75": v}
    q = statistics.quantiles(values, n=4, method="inclusive")
    return {"p25": q[0], "p50": statistics.median(values), "p75": q[2]}


def aggregate(records: list[dict], lore_words: list[str] = LORE_WORDS) -> dict:
    # 월간 결산처럼 메시지 목록이 없는 기록은 형식이 달라 뺀다
    records = [r for r in records if r.get("msgs")]
    texts = [_text(r, t) for r in records for _, t in r["msgs"]]
    n = len(texts) or 1
    regs = [register_of(t) for t in texts]
    return {
        "posts": len(records),
        "messages": len(texts),
        "msg_len": _pct([len(t) for t in texts]),
        "msgs_per_post": _pct([len(r["msgs"]) for r in records]),
        "ending": {k: regs.count(k) / n for k in ("jondaet", "banmal", "neutral")},
        "emoji_rate": sum(bool(EMOJI.search(t)) for t in texts) / n,
        "laugh_rate": sum(bool(re.search(r"[ㅋㅎ]", t)) for t in texts) / n,
        "cry_rate": sum(bool(re.search(r"[ㅠㅜ]", t)) for t in texts) / n,
        "lore_rate": sum(any(w in t for w in lore_words) for t in texts) / n,
        "joint_rate": sum("+" in r["member"] for r in records) / (len(records) or 1),
    }


def render_markdown(by_group: dict[str, dict]) -> str:
    head = ("| 그룹 | 글 | 메시지 | 길이 p25/p50/p75 | 글당 메시지 p50 | 존댓말/반말/중립 | 이모지 | ㅋㅎ | ㅠㅜ | 세계관 | 합동 |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|")
    rows = []
    for g, a in sorted(by_group.items()):
        L, e = a["msg_len"], a["ending"]
        rows.append(
            f"| {g} | {a['posts']} | {a['messages']} | {L['p25']:.0f}/{L['p50']:.0f}/{L['p75']:.0f} | "
            f"{a['msgs_per_post']['p50']:.1f} | {e['jondaet']:.0%}/{e['banmal']:.0%}/{e['neutral']:.0%} | "
            f"{a['emoji_rate']:.0%} | {a['laugh_rate']:.0%} | {a['cry_rate']:.0%} | {a['lore_rate']:.0%} | {a['joint_rate']:.0%} |")
    return ("# 버블 말투 패턴 (집계만)\n\n"
            "원문은 저장소 밖에 있다. 이 표는 `scripts/aggregate_patterns.py`가 만든 숫자다.\n\n"
            + head + "\n" + "\n".join(rows) + "\n")


def main() -> None:
    raw = Path(os.environ.get("AFTER_WHITE_RAW", Path.home() / "after-white-raw" / "bubble")).expanduser()
    if not raw.is_dir():
        print("원문 없음, 건너뜀")
        return
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in sorted(raw.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                groups[r["group"]].append(r)
    by_group = {g: aggregate(rs) for g, rs in groups.items()}
    by_group["(전체)"] = aggregate([r for rs in groups.values() for r in rs])
    out = ROOT / "docs" / "bubble-patterns.md"
    out.write_text(render_markdown(by_group), encoding="utf-8")
    print(f"{out} ({len(groups)}개 그룹)")


if __name__ == "__main__":
    main()
