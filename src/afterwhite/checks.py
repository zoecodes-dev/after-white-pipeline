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
# 두려움이 새는 모양의 표지. 마음이 열린 때가 아닌데 새거나, 열려 있어도 두 번 넘게 새면 너무 잦다.
# ponytail: 낱말 규칙이라 다른 표현으로 새면 못 센다. 히엠(진지하게 말함)은 규칙으로 잡기 어려워 비워 둔다.
LEAK_MARKERS = {
    "ver": re.compile(r"^(아 잠깐|그게 그러니까)"),
    "otum": re.compile(r"(내일도|또)\s?(올|와)"),
    "hyun": re.compile(r"진짜\?\s*진짜"),
    "anjo": re.compile(r"^죄송"),
}
# 사람의 버릇은 가끔 나와야 버릇이다. 방송 하나에서 HABIT_MAX번을 넘으면 너무 잦다.
HABIT_MARKERS = {"hiems": re.compile(r"…\??$")}
HABIT_MAX = 2
LORE_WORDS = ("흐윗", "천국", "호수", "인간 세계", "색이 없")
LORE_MAX_SHARE = 0.1
MARKDOWN = re.compile(r"(\*\*|^#|^- |\n- )")


@dataclass(frozen=True)
class Violation:
    member_id: str
    code: str
    detail: str


SEP = re.compile(r"\s*/\s*|\n")  # 메시지 경계. 보낼 때(broadcast)와 검사할 때가 같은 규칙을 쓴다


def split_messages(text: str) -> list[str]:
    return [m.strip() for m in SEP.split(text) if m.strip()]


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


def filtered_hits(text: str, rules: dict) -> list[str]:
    """버블 앱은 띄어쓰기를 빼고 금지어를 거른다. "안 자지"처럼 우연히 붙는 말도 막힌다."""
    flat = re.sub(r"[\s/]", "", text)
    return [w for w in rules.get("filtered_words", []) if w in flat]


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
    for word in filtered_hits(text, rules):
        v("filtered_word", f"금지어로 걸림: {word}")
    if rules.get("no_markdown") and MARKDOWN.search(text):
        v("markdown", "문서 형식 사용")
    if ctx.get("reacting"):
        for word in rules["fan_words_banned_when_reacting"]:
            if re.search(rf"(던|은|는|한|운|인)\s?{word}", text):
                v("fan_called_person", f"위드를 '{word}'로 부름")
    if not member["uses_neo"] and re.search(r"(^|\s)너(는|가|를|도|한테|의)?(\s|$)", text):
        v("neo", "'너'를 쓰지 않는 멤버가 '너'를 씀")

    for address in member["member_address"].values():
        if address.endswith(("야", "아")) and re.search(
                rf"{address}(?:한테|한텐|에게|가|는|를|랑|도|의|\s*(?:얘기|이야기|깨우|말은|말이))", text):
            v("vocative_as_name", f"부르는 말을 이름처럼 씀: {address}")

    # 멤버별 ------------------------------------------------------------
    # 머뭇거림(베르)·칭찬 되묻기(현)·다음 방문 확인(오툼)은 두려움이 새는 순간이라
    # 메시지마다 요구하지 않는다. 너무 잦은지는 broadcast_issues가 방송 단위로 본다.
    if member_id == "ver":
        first = next((r for r in regs if r != "neutral"), None)
        if first == "banmal":
            v("register", "처음부터 반말")

    elif member_id == "otum":
        if "jondaet" in regs:
            v("register", "오툼이 존댓말을 씀")
        if ctx.get("fan_apologized") and LEAK_MARKERS["otum"].search(text):
            v("guilt", "미안해하는 위드에게 다음 방문을 요구함")
        if "마음이 젖" in text:
            v("literal_metaphor", "비유를 직접 말함")

    elif member_id == "hyun":
        if not ctx.get("praised"):
            if "banmal" in regs:
                v("register", "칭찬 없이 반말")
            for m in msgs:
                if not re.search(r"[.?!]$", m):
                    v("punctuation", f"마침표 없음: {m}")
                    break

    elif member_id == "hiems":
        if "jondaet" in regs:
            v("register", "히엠이 존댓말을 씀")

    elif member_id == "anjo":
        if "banmal" in regs:
            v("register", "안주가 반말을 씀")
        if re.search(r"모르(겠|는|다|ㄴ)|몰라", text):
            v("says_dont_know", "'모른다'고 말함")
        if not ctx.get("fear_touched") and not text.rstrip().endswith(member["signature"]):
            v("no_star", "✦ 없음")

    return out


def broadcast_issues(member_id: str, texts: list[str], spec: dict, leak_ok: bool = False) -> list[Violation]:
    """한 방송(여러 반응)의 메시지 전체를 본다: 두려움이 너무 자주 새는지, 세계관 낱말이 많은지."""
    msgs = [m for t in texts for m in split_messages(t)]
    out = []
    marker = LEAK_MARKERS.get(member_id)
    leaks = sum(1 for m in msgs if marker and marker.search(m))
    if leaks and not leak_ok:
        out.append(Violation(member_id, "leak_unprompted", f"계기 없이 두려움 표현 {leaks}번"))
    elif leaks > 1:
        out.append(Violation(member_id, "leak_overuse", f"두려움 표현 {leaks}번"))
    habit = HABIT_MARKERS.get(member_id)
    habits = sum(1 for m in msgs if habit and habit.search(m))
    if habits > HABIT_MAX:
        out.append(Violation(member_id, "habit_overuse", f"버릇 {habits}번"))
    lore = sum(1 for m in msgs if any(w in m for w in LORE_WORDS))
    if msgs and lore / len(msgs) > LORE_MAX_SHARE:
        out.append(Violation(member_id, "lore_heavy", f"세계관 낱말 {lore}/{len(msgs)}"))
    return out
