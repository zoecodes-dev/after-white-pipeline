"""회상 유사도 하한(MIN_SIMILARITY)을 지어낸 예문으로 잰다. 모델은 부르지 않고 임베딩만 쓴다.

  BGE_M3_BACKEND=ollama python scripts/measure_recall.py

예문은 전부 지어낸 것이다. 실제 버블 원문을 넣지 않는다.
shortcut: 순위에 salience·최근성을 넣지 않고 유사도만 본다. 실제 팬 기억이 쌓이면 DB 회상으로 바꾼다.
"""
from __future__ import annotations

import asyncio

from afterwhite.embeddings import make_embedder
from afterwhite.memory import MIN_SIMILARITY, RECALL_FAN

FLOORS = (0.45, 0.5, 0.52, 0.55, 0.58, 0.6, 0.65)

# 위드 한 명분: (저장된 기억, [(답장, 떠올라야 할 기억 번호 또는 None)])
FANS = [
    (["시험 기간이라 밤새 공부한대", "고양이를 새로 데려왔대", "다음 주에 이사 간대", "편의점 알바를 시작했대",
      "요즘 잠을 잘 못 잔대"],
     [("시험 드디어 끝났어요!!", 0), ("우리 냥이 사진 보여줄까", 1), ("이삿짐 싸느라 죽겠어", 2),
      ("알바하다가 진상 만났어", 3), ("어제도 새벽까지 뒤척였어", 4), ("오늘 점심 뭐 먹었어?", None),
      ("베르 오늘 노래 좋았어", None), ("다음 방송 언제 해?", None)]),
    (["대학에 합격했대", "기타를 배우기 시작했대", "할머니 댁에서 지내고 있대", "감기에 걸렸대",
      "달리기 대회를 준비한대"],
     [("새내기 OT 다녀왔어요", 0), ("코드 잡는 게 너무 어려워", 1), ("시골은 밤에 진짜 조용해", 2),
      ("목이 아직도 칼칼해", 3), ("10km 완주했어!", 4), ("잘 자요", None), ("ㅋㅋㅋㅋ", None),
      ("오늘 옷 예쁘다", None)]),
    (["첫 회사에 출근했대", "강아지가 아파서 걱정이래", "일본 여행을 간대", "매운 음식을 좋아한대",
      "수영을 배운대"],
     [("팀장님이 무서워", 0), ("초코 병원 다녀왔는데 괜찮대", 1), ("오사카 도착했어", 2),
      ("마라탕 또 먹었지", 3), ("드디어 물에 떴어", 4), ("보고 싶었어", None), ("오늘도 화이팅", None),
      ("무슨 색 좋아해?", None)]),
]


def score(rows: list[tuple[list[float], int | None]], floor: float) -> dict[str, int]:
    """rows는 (기억마다의 유사도, 정답 번호). found=떠올라야 할 것이 떠오름, noise=무관한 기억이 끼어든 수,
    quiet=정답 없는 답장에 아무것도 안 넣음."""
    out = {"found": 0, "answerable": 0, "noise": 0, "quiet": 0, "silent": 0}
    for sims, expected in rows:
        picked = sorted((i for i, s in enumerate(sims) if s >= floor), key=lambda i: -sims[i])[:RECALL_FAN]
        out["noise"] += sum(i != expected for i in picked)
        if expected is None:
            out["silent"] += 1
            out["quiet"] += not picked
        else:
            out["answerable"] += 1
            out["found"] += expected in picked
    return out


async def main() -> None:
    embedder = make_embedder("bge-m3")
    rows = []
    for memories, queries in FANS:
        stored = await embedder.embed(memories)
        asked = await embedder.embed([q for q, _ in queries])
        rows += [([sum(a * b for a, b in zip(q, m)) for m in stored], e) for q, (_, e) in zip(asked, queries)]
    print(f"답장 {len(rows)}개, 지금 하한 {MIN_SIMILARITY[embedder.name]}")
    print("하한   정답 떠오름   무관 기억(총)   정답 없는 답장에 조용")
    for floor in FLOORS:
        s = score(rows, floor)
        print(f"{floor:.2f}   {s['found']:>2}/{s['answerable']}        {s['noise']:>3}            "
              f"{s['quiet']}/{s['silent']}")


if __name__ == "__main__":
    asyncio.run(main())
