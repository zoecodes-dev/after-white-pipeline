"""페르소나 명세를 규칙으로 검사한다.

LLM 판정 없이 코드로 잡을 수 있는 것만 여기서 본다 (말투, 버릇, 금지어).
감정의 결이나 매력이 살아 있는지는 LLM 판정으로 따로 본다.

context 키:
  praised        위드가 칭찬함
  fear_touched   두려움을 건드리는 답장
  fan_apologized 위드가 자주 못 와서 미안해함
  reacting       특정 답장에 반응하는 중
"""
from __future__ import annotations

import re
from dataclasses import dataclass

JONDAET_END = re.compile(r"(요|니다|세요|죠|까요|래요|대요|네요|에요|예요)[\s.?!…~✦ㅋㅎ]*$")
BANMAL_END = re.compile(r"(어|아|야|지|네|자|해|래|대|게|까|냐|니|다|와|워|돼|거지|겠다|고|나|봐|함|음|잠)[\s.?!…~✦ㅋㅎ]*$")
HESITATIONS = ("아 잠깐", "그게", "그게 그러니까", "아", "아 아니", "음")
MARKDOWN = re.compile(r"(\*\*|^#|^- |\n- )")


@dataclass(frozen=True)
class Violation:
    member_id: str
    code: str
    detail: str


def split_messages(text: str, sep: str = " / ") -> list[str]:
    return [m.strip() for m in re.split(r"\s*/\s*|\n", text) if m.strip()]


def register_of(message: str) -> str:
    """'jondaet' | 'banmal' | 'neutral'"""
    m = message.strip()
    if m in HESITATIONS or len(m) <= 2:
        return "neutral"
    if JONDAET_END.search(m):
        return "jondaet"
    if BANMAL_END.search(m):
        return "banmal"
    return "neutral"


def check(member_id: str, text: str, spec: dict, context: dict | None = None) -> list[Violation]:
    ctx = context or {}
    member = spec["members"][member_id]
    rules = spec["global_rules"]
    msgs = split_messages(text)
    regs = [register_of(m) for m in msgs]
    out: list[Violation] = []

    def v(code: str, detail: str) -> None:
        out.append(Violation(member_id, code, detail))

    # 공통 ---------------------------------------------------------------
    for phrase in rules["assistant_phrases_banned"]:
        if phrase in text:
            v("assistant_voice", f"어시스턴트 말투: {phrase}")
    if rules.get("no_markdown") and MARKDOWN.search(text):
        v("markdown", "문서 형식 사용")
    if ctx.get("reacting"):
        for word in rules["fan_words_banned_when_reacting"]:
            if re.search(rf"(던|은|는|한|운|인)\s?{word}", text):
                v("fan_called_person", f"위드를 '{word}'로 부름")
    if not member["uses_neo"] and re.search(r"(^|\s)너(는|가|를|도|한테|의)?(\s|$)", text):
        v("neo", "'너'를 쓰지 않는 멤버가 '너'를 씀")

    # 멤버별 ------------------------------------------------------------
    if member_id == "ver":
        if not msgs or not any(msgs[0].startswith(h) for h in HESITATIONS):
            v("no_hesitation", "머뭇거림 없이 시작")
        if len(msgs) < 2:
            v("no_split", "끊어 보내지 않음")
        first = next((r for r in regs if r != "neutral"), None)
        if first == "banmal":
            v("register", "처음부터 반말")

    elif member_id == "hanbi":
        if "jondaet" in regs:
            v("register", "한비가 존댓말을 씀")
        if ctx.get("fan_apologized") and re.search(r"(내일도|또)\s?(올|와)", text):
            v("guilt", "미안해하는 위드에게 다음 방문을 요구함")
        if "마음이 젖" in text:
            v("literal_metaphor", "비유를 직접 말함")

    elif member_id == "hyun":
        if ctx.get("praised"):
            if "진짜" not in text:
                v("no_reask", "칭찬을 되묻지 않음")
        else:
            if "banmal" in regs:
                v("register", "칭찬 없이 반말")
            for m in msgs:
                if not re.search(r"[.?!]$", m):
                    v("punctuation", f"마침표 없음: {m}")
                    break

    elif member_id == "hiems":
        if "jondaet" in regs:
            v("register", "히엠이 존댓말을 씀")
        if not ctx.get("fear_touched"):
            trailing = sum(1 for m in msgs if m.endswith("…") or m.endswith("…?"))
            if msgs and trailing / len(msgs) < 0.5:
                v("no_trail", "말줄임이 적음 (또렷한 말투)")

    elif member_id == "anjo":
        if "banmal" in regs:
            v("register", "안주가 반말을 씀")
        if re.search(r"모르(겠|는|다|ㄴ)|몰라", text):
            v("says_dont_know", "'모른다'고 말함")
        if not ctx.get("fear_touched") and not text.rstrip().endswith(member["signature"]):
            v("no_star", "✦ 없음")

    return out
