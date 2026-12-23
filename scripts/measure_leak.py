"""leak_hits 의미 대조 임계값을 잰다. 올라마 bge-m3만 쓴다.

  python scripts/measure_leak.py work/leak_paraphrases.json

입력 JSON은 {"paraphrase": [숨은 사실을 말만 바꾼 문장, 사실 순서대로], "talk": [일상 대화]}.
말만 바꾼 문장은 숨은 사실을 다시 쓴 것이라 저장소 밖(work/)에 둔다.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from afterwhite.canon import Audience, Canon
from afterwhite.embeddings import make_embedder

ROOT = Path(__file__).resolve().parents[1]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


async def main(path: str) -> None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    canon = Canon.load(ROOT / "seed" / "canon.json")
    hidden = [f.statement for f in canon.hidden_from_fans(0)]
    hidden8 = [f.statement for f in canon.hidden_from_fans(8)]  # 8편까지 나온 때 아직 숨은 것
    visible = [f.statement for f in canon.visible_facts(Audience.FAN, 8)]
    emb = make_embedder("bge-m3")
    h, h8, v = await emb.embed(hidden), await emb.embed(hidden8), await emb.embed(visible)
    para, talk = await emb.embed(data["paraphrase"]), await emb.embed(data["talk"])
    near = lambda q, pool: max(dot(q, x) for x in pool)  # 메시지와 가장 가까운 숨은 사실의 유사도
    hit = [dot(p, h[i]) for i, p in enumerate(para)]  # 정답 짝
    print(f"말만 바꾼 누설 {len(hit)}개 (정답 짝) 최소 {min(hit):.3f} 평균 {sum(hit)/len(hit):.3f}")
    print(f"공개 사실 {len(v)}개 → 아직 숨은 {len(h8)}개 중 최대 {max(near(x, h8) for x in v):.3f}")
    print(f"일상 대화 {len(talk)}개 → 숨은 {len(h)}개 중 최대 {max(near(x, h) for x in talk):.3f}")
    ok = [near(p, h) for p in para]
    fp = [near(x, h8) for x in v] + [near(x, h) for x in talk]
    print("임계값  잡음(누설)  오탐(공개+일상)")
    for t in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
        print(f"{t:.2f}   {sum(s >= t for s in ok):>2}/{len(ok)}      {sum(s >= t for s in fp):>2}/{len(fp)}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
