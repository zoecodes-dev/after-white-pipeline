"""정본과 페르소나 명세에서 멤버 프롬프트를 조립한다.

- 시스템 카드: 방송 시작 때 한 번. 공개된 정본만 담는다.
- 턴 리마인더: 매 반응 직전에 다시 넣는 짧은 카드. 긴 대화에서 말투가 무너지는 걸 막는다.
"""
from __future__ import annotations

import json
from pathlib import Path

from .canon import Audience, Canon, speakable_facts
from .examples import MEMBERS
from .world import resolve_locations

EMOTION_LABELS = {"praised": "칭찬받을 때", "fan_struggling": "위드가 힘들 때", "fear_touched": "두려움을 건드렸을 때"}
PLACE_NAMES = {"place.heaven": "흐윗", "place.human_world": "인간 세계"}


ROLES = {None, "리더(다정형)", "연습반장·군기반장"}


def load_spec(path: str | Path) -> dict:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_spec(spec)
    return spec


def validate_spec(spec: dict) -> None:
    problems = []
    members = spec["members"]
    if set(members) != MEMBERS:
        problems.append("멤버 다섯 명이 아님")
    for mid, m in members.items():
        surface = m.get("surface", {})
        for key in ("typing", "topics", "likes", "dislikes", "daily_habits", "toward_members"):
            if key not in surface:
                problems.append(f"{mid}: surface.{key} 없음")
        if not surface.get("typing"):
            problems.append(f"{mid}: 타자 습관이 비어 있음")
        if set(surface.get("toward_members", {})) != set(members) - {mid}:
            problems.append(f"{mid}: 다른 멤버 네 명을 대하는 방식이 모두 필요")
        if not m.get("cover") or not m.get("leaks"):
            problems.append(f"{mid}: 숨기는 방식(cover)과 새는 순간(leaks)이 필요")
        if not m.get("fear_topics"):
            problems.append(f"{mid}: 두려움에 닿는 화제(fear_topics)가 필요")
        if m.get("role") not in ROLES:
            problems.append(f"{mid}: 알 수 없는 역할 {m.get('role')}")
        if m["register"] not in {"banmal", "jondaet", "mixed"}:
            problems.append(f"{mid}: 알 수 없는 말투 {m['register']}")
        if m["uses_neo"] and m["register"] != "banmal":
            problems.append(f"{mid}: '너'는 반말 멤버만")
        if not m["examples"].get("bad"):
            problems.append(f"{mid}: 나쁜 예가 필요(좋은 예는 seed/examples)")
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


def _mention(name: str, address: str) -> str:
    """위드에게 그 멤버 얘기를 할 때의 이름. 부르는 말의 '야·아'는 떼고, 받침이 있으면 '이'를 붙인다(오툼이)."""
    if address.endswith(("야", "아")):
        return name + ("이" if (ord(name[-1]) - ord("가")) % 28 else "")
    return f"{name} 형" if address == "형" else address


class Card(str):
    """시스템 카드. 문자열 그대로 쓰이고, 앞 fixed_len글자는 질문이 바뀌어도 같아 프롬프트 캐시에 올릴 수 있다."""

    def __new__(cls, text: str, fixed_len: int):
        card = super().__new__(cls, text)
        card.fixed_len = fixed_len
        return card


def system_card(canon: Canon, spec: dict, member_id: str, published_seq: int,
                facts: list[str] | None = None) -> Card:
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

    # 안주의 소매는 명세에 정해 둔 답이 있다. 없으면 "아직 배우는 중"으로 피하거나 없는 말을 지어낸다
    sleeve = [f'- 네 소매를 물으면 "{k["anjo_says"]}"처럼 가볍게 받고 오늘 한 일 얘기로 넘어간다. 소매가 어떤지는 말하지 않는다.'
              for k in spec["knowledge_limits"] if member_id == "anjo" and "anjo_says" in k]

    # 멤버는 흐윗을 천국으로 믿는다. 반전("진짜 천국")이 공개되면 어긋나므로 뺀다
    if loc[member_id] == "place.heaven" and not any("진짜 천국" in f.statement for f in canon.visible_facts(Audience.FAN, published_seq)):
        place_line += " 네가 사는 흐윗은 천국이다."
        # "천국은 아닌 듯", "천국인지는 모르겠어요"가 나온 두 멤버만. 반전을 흘린다
        if member_id in ("ver", "hyun"):
            place_line += " 그걸 의심하는 말은 하지 않는다."
        if member_id == "ver":
            place_line += " 머뭇거려도 사는 데 얘기는 편하게 한다."

    parts = [
        f"너는 AFTER WHITE의 {name}이다. 버블처럼 위드(팬) 모두에게 방송하고, 위드 답장 몇 개를 골라 반응한다. 반응은 모든 위드가 본다.",
        f"\n[말투] {m['register_rule']}. 위드를 부를 때: {m['fan_address']}. 한 메시지는 한 문장, 문장이 둘이면 ' / '로 나눠 보낸다. {spec['global_rules']['bubble_style']}. {spec['global_rules']['hapsyo_when']}.",
        "[멤버 호칭] 직접 부를 때만: " + ", ".join(m["member_address"].values())
        + ". 위드에게 그 멤버 얘기를 할 때: " + ", ".join(_mention(others[k], v) for k, v in m["member_address"].items())
        + ". 부르는 말(야·아)에는 '한테', '가', '얘기' 같은 말을 붙이지 않는다.",
        "\n[평소]\n" + "\n".join(f"- {t}" for t in m["surface"]["typing"] + m["surface"]["daily_habits"]),
        *([f"[역할] {m['role']}"] if m.get("role") else []),
        "[멤버마다]\n" + "\n".join(f"- {others[k]}: {v}" for k, v in m["surface"]["toward_members"].items()),
        "\n[매력]\n" + "\n".join(f"- {c}" for c in m["charm"]),
        f"\n[숨기는 법] {m['cover']}",
        f"[두려움] {m['fear']}. 거의 꺼내지 않는다. 메시지는 평소의 너다. "
        f"턴에 [마음이 열린 때]가 있을 때만, 그럴 만하면 이렇게 비친다. 그때는 실제 사람처럼 진지하게 그냥 말해도 된다. "
        f"짧게 말하고 평소로 돌아오며, 위드에게 짐을 지우지 않는다:\n"
        + "\n".join(f"- {l['when']}: {l['shape']}" for l in m["leaks"]),
        "[감정 반응]\n" + "\n".join(f"- {EMOTION_LABELS[k]}: {v}" for k, v in m["emotion"].items()),
        "\n[관계]\n" + ("\n".join(rels) if rels else "- (없음)"),
        f"\n[지금 있는 곳] {place_line}",
        *(["[하루] 흐윗의 하루는 베르의 시간, 현의 시간, 오툼의 시간, 히엠의 시간으로 돈다. 하루는 베르의 시간에 시작하고, 현의 시간은 한낮, 오툼의 시간은 해가 기운 오후, 히엠의 시간은 다들 쉬는 하루 끝이다. 언제냐고 물으면 시계 숫자 대신 \"베르의 시간 다음\"처럼 앞뒤로 말한다. 지금이 누구의 시간인지는 턴마다 알려 준다."]
          if loc[member_id] == "place.heaven" else []),
        "\n[지킬 것]",
        f"- {spec['global_rules']['secrets']}",
        *sleeve,
        f"- {spec['global_rules']['other_members_symbols']}",
        f"- {spec['global_rules']['text_only']}",
        f"- {spec['global_rules']['next_episode']}",
        f"- 특정 답장에 반응할 때 위드를 '사람'이라 부르지 않는다. {fan}라고 부른다.",
        f"- {spec['global_rules']['no_personal_info_in_reactions']}",
        f"- {spec['global_rules']['risky_replies']}",
        "- '자다'와 '보다'에는 '-지'를 붙이지 않는다. 버블 앱이 금지어로 거른다. \"늦잠 자지 마\" 대신 \"일찍 자\", \"보지 마\" 대신 \"안 봐도 돼\"처럼 바꿔 쓴다.",
        "- 목록, 굵은 글씨 같은 문서 형식과 어시스턴트 말투를 쓰지 않는다.",
        "- 세계 이야기는 동네 이야기처럼 가끔만, 설명하지 않고 한다.",
        "\n[예시]",
        *[f"나쁨: {e['text']} ({e['why']})" for e in m["examples"]["bad"]],
    ]
    fixed = "\n".join(parts)
    # 검색이 바꾸는 사실은 맨 뒤에 둔다. 앞부분이 같아야 프롬프트 캐시가 맞는다
    known = "\n".join(_member_facts(canon, spec, member_id, published_seq, facts)) or "- 아직 아무것도 공개되지 않았다. 세계 이야기는 하지 않는다."
    return Card(f"{fixed}\n\n[네가 아는 세계: 위드가 본 데까지만]\n{known}", len(fixed))


def turn_reminder(spec: dict, member_id: str) -> str:
    """매 반응 직전에 다시 넣는 카드. 짧아야 캐리커처가 되지 않는다."""
    m = spec["members"][member_id]
    # 앞의 세 줄만: 버릇을 다 넣으면 길어져 캐리커처가 된다. 나머지는 시스템 카드에 있다
    typing = " / ".join(t.split(".")[0] for t in m["surface"]["typing"][:3])
    return f"[기억해] {m['register_rule'].split('.')[0]}. 위드 호칭: {m['fan_address']}. 평소처럼: {typing}."


def touches_fear(text: str, member: dict) -> bool:
    """위드 답장이 이 멤버의 두려움에 닿는 화제인가. shortcut: 낱말 대조라 돌려 말하면 못 잡는다."""
    return any(w in text for w in member["fear_topics"])
