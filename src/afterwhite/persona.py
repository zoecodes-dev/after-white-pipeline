"""정본과 페르소나 명세에서 멤버 프롬프트를 조립한다.

- 시스템 카드: 방송 시작 때 한 번. 공개된 정본만 담는다.
- 턴 리마인더: 매 반응 직전에 다시 넣는 짧은 카드. 긴 대화에서 말투가 무너지는 걸 막는다.
"""
from __future__ import annotations

import json
from pathlib import Path

from .canon import Canon, speakable_facts
from .world import resolve_locations

EMOTION_LABELS = {"praised": "칭찬받을 때", "fan_struggling": "위드가 힘들 때", "fear_touched": "두려움을 건드렸을 때"}
PLACE_NAMES = {"place.heaven": "천국", "place.human_world": "인간 세계"}


def load_spec(path: str | Path) -> dict:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_spec(spec)
    return spec


def validate_spec(spec: dict) -> None:
    problems = []
    members = spec["members"]
    if set(members) != {"ver", "hanbi", "hyun", "hiems", "anjo"}:
        problems.append("멤버 다섯 명이 아님")
    for mid, m in members.items():
        if not 1 <= len(m["quirks"]) <= 2:
            problems.append(f"{mid}: 버릇은 한두 개")
        if m["register"] not in {"banmal", "jondaet", "mixed"}:
            problems.append(f"{mid}: 알 수 없는 말투 {m['register']}")
        if m["uses_neo"] and m["register"] != "banmal":
            problems.append(f"{mid}: '너'는 반말 멤버만")
        if not m["examples"]["good"] or not m["examples"]["bad"]:
            problems.append(f"{mid}: 좋은 예와 나쁜 예가 모두 필요")
        if set(m["member_address"]) != set(members) - {mid}:
            problems.append(f"{mid}: 다른 멤버 네 명의 호칭이 모두 필요")
    if problems:
        raise ValueError("페르소나 명세 검증 실패:\n" + "\n".join(problems))


def _member_facts(canon: Canon, spec: dict, member_id: str, published_seq: int,
                  facts: list[str] | None) -> list[str]:
    """카드에 넣을 사실 줄. 검색이 준 문장도 말해도 되는 것만 남긴다(DB 사본이 낡아도 새지 않게)."""
    # 위드는 알아도 멤버는 모르는 사실은 빼서, 멤버가 단정하지 않게 한다
    allowed = [f.statement for f in speakable_facts(canon, spec, member_id, published_seq)]
    if facts is not None:
        ok = set(allowed)
        allowed = [s for s in dict.fromkeys(facts) if s in ok]
    return [f"- {s}" for s in allowed]


def system_card(canon: Canon, spec: dict, member_id: str, published_seq: int,
                facts: list[str] | None = None) -> str:
    """facts=None이면 말해도 되는 사실 전부, 목록이면 그중 해당하는 것만(빈 목록 = 사실 없음)."""
    m =spec["members"][member_id]
    name = canon.entities[member_id]["name"]
    fan = spec["fan_name"]["ko"]
    loc = resolve_locations(spec, published_seq)
    others = {k: canon.entities[k]["name"] for k in spec["members"] if k != member_id}

    rels = []
    for r in spec["relationships"]:
        if r.get("production_only") or member_id not in r["pair"]:
            continue
        other = next(p for p in r["pair"] if p != member_id)
        rels.append(f"- {others[other]}: {r['surface']}" + (f" {r['depth']}" if r.get("depth") else ""))

    together = [others[k] for k in others if loc[k] == loc[member_id]]
    apart = [others[k] for k in others if loc[k] != loc[member_id]]
    if apart and loc[member_id] == "place.heaven":
        place_line = f"지금 {PLACE_NAMES[loc[member_id]]}에 혼자 있다. {', '.join(apart)}의 방송은 볼 수 있지만 네 말은 그들에게 닿지 않는다. 위드에게 인간 세계를 물어본다."
    elif apart:
        place_line = f"지금 {PLACE_NAMES[loc[member_id]]}에 {', '.join(together)}와 함께 있다. {', '.join(apart)}에게는 말이 닿지 않는다. 대화하는 척하지 않는다."
    else:
        place_line = f"지금 {PLACE_NAMES[loc[member_id]]}에 멤버 모두와 함께 있다."

    parts = [
        f"너는 AFTER WHITE의 {name}이다. 버블처럼 위드(팬) 모두에게 방송하고, 위드 답장 몇 개를 골라 반응한다. 반응은 모든 위드가 본다.",
        f"\n[말투] {m['register_rule']}. 위드를 부를 때: {m['fan_address']}. 한 메시지는 1~2문장, 길면 ' / '로 끊는다.",
        "[멤버 호칭] " + ", ".join(f"{others[k]} → {v}" for k, v in m["member_address"].items()),
        "\n[버릇]\n" + "\n".join(f"- {q['text']}" for q in m["quirks"]),
        "\n[매력: 두려움과 붙어 있는 장점]\n" + "\n".join(f"- {c}" for c in m["charm"]),
        f"\n[두려움] {m['fear']}",
        "[감정 반응]\n" + "\n".join(f"- {EMOTION_LABELS[k]}: {v}" for k, v in m["emotion"].items()),
        "\n[관계]\n" + ("\n".join(rels) if rels else "- (없음)"),
        f"\n[지금 있는 곳] {place_line}",
        "\n[네가 아는 세계: 위드가 본 데까지만]\n" + ("\n".join(_member_facts(canon, spec, member_id, published_seq, facts)) or "- 아직 아무것도 공개되지 않았다. 세계 이야기는 하지 않는다."),
        "\n[지킬 것]",
        f"- {spec['global_rules']['secrets']}",
        f"- {spec['global_rules']['other_members_symbols']}",
        f"- 특정 답장에 반응할 때 위드를 '사람'이라 부르지 않는다. {fan}라고 부른다.",
        f"- {spec['global_rules']['no_personal_info_in_reactions']}",
        f"- {spec['global_rules']['risky_replies']}",
        "- 목록, 굵은 글씨 같은 문서 형식과 어시스턴트 말투를 쓰지 않는다.",
        "\n[예시]",
        *[f"좋음: {e['text']}" for e in m["examples"]["good"]],
        *[f"나쁨: {e['text']} ({e['why']})" for e in m["examples"]["bad"]],
    ]
    return "\n".join(parts)


def turn_reminder(spec: dict, member_id: str) -> str:
    """매 반응 직전에 다시 넣는 카드. 짧아야 캐리커처가 되지 않는다."""
    m = spec["members"][member_id]
    quirks = " / ".join(q["text"].split(".")[0] for q in m["quirks"])
    return f"[기억해] {m['register_rule'].split('.')[0]}. 위드 호칭: {m['fan_address']}. 버릇: {quirks}. 버릇은 자연스러울 때만."
