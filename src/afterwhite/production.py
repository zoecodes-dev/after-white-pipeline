"""제작 보조: 2단계 콘티 초안 → 정본 위반 검사 → 재작성(ADR-002, ADR-010).

프롬프트의 정본은 허용 목록뿐이다: 공개 시점이 있는 정본 사실 문장, 멤버 이름, 1·2단계 이름.
`production` extra(langgraph)가 필요하다. 팬 방송 경로에서 import하지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .canon import Audience
from .decisions import PROMPT_DECISIONS
from .guard import CanonViolation, Guard, rejected_block
from .llm import Backend, complete

MAX_REWRITES = 2
SYSTEM = (
    "아이돌 IP AFTER WHITE의 영상 콘티 초안을 쓰는 제작 보조다.\n"
    "- [공개 설정]과 어긋나지 않게 쓰고, 새 세계 설정은 만들지 않는다.\n"
    "- [버린 안]은 이유가 있어 버린 것이니 말을 바꿔서도 쓰지 않는다.\n"
    "- 컷 번호를 붙여 화면, 동작, 소리를 적는다.\n"
    "- 콘티만 답한다."
)
# 재작성에 알려 주는 것은 위반 종류뿐이다. 이전 초안과 걸린 낱말(detail)은 넣지 않는다.
KIND_LABELS = {"hidden": "공개 설정 밖의 내용", "rejected": "버린 안을 다시 씀", "contradiction": "공개 설정과 어긋남",
               "unjudged": "검사하지 못함"}


@dataclass(frozen=True)
class Conti:
    draft: str
    violations: tuple[CanonViolation, ...]  # 빈 튜플 = 통과
    attempts: int


class _State(TypedDict, total=False):
    draft: str
    violations: tuple[CanonViolation, ...]
    attempts: int


async def _draft_prompt(guard: Guard, stages: list[dict], member_id: str | None) -> str:
    canon, members = guard.canon, guard.spec["members"]
    if member_id is not None and member_id not in members:
        raise ValueError(f"알 수 없는 멤버: {member_id}")
    last = canon.last_seq
    facts = [f"- {f.statement}" for f in
             await guard.clean(canon.visible_facts(Audience.FAN, last), None, last, key=lambda f: f.statement)]
    names = {s["stage_no"]: s["name"] for s in stages}
    focus = f"\n[중심 멤버] {canon.entities[member_id]['name']}" if member_id else ""
    rejected = await guard.rejected_options(member_id, PROMPT_DECISIONS)
    return (
        f"[멤버] {', '.join(canon.entities[m]['name'] for m in members)}{focus}\n"
        f"[이야기 단계] 1단계 {names[1]} → 2단계 {names[2]}\n"
        "[공개 설정]\n" + "\n".join(facts) +
        ("\n\n" + rejected_block(rejected) if rejected else "") +
        f"\n\n2단계 '{names[2]}'의 콘티 초안을 써 주세요."
    )


async def draft_conti(guard: Guard, stages: list[dict], writer: Backend, judge: Backend,
                      member_id: str | None = None) -> Conti:
    """초안을 쓰고 검사해, 위반이면 MAX_REWRITES번까지 처음부터 다시 쓴다."""
    base = await _draft_prompt(guard, stages, member_id)

    async def write(state: _State) -> _State:
        prompt = base
        if state.get("violations"):
            labels = ", ".join(dict.fromkeys(KIND_LABELS[v.kind] for v in state["violations"]))
            prompt += f"\n\n[앞 초안의 위반 종류] {labels}\n처음부터 다시 써 주세요."
        draft = (await complete(writer, SYSTEM, prompt)).strip()
        if not draft:
            raise RuntimeError("모델이 빈 초안을 돌려줬어요")
        return {"draft": draft, "attempts": state.get("attempts", 0) + 1}

    async def check(state: _State) -> _State:
        found = await guard.canon_violations(state["draft"], member_id=None, published_seq=None, judge=judge,
                                            focus=member_id)
        return {"violations": tuple(found)}

    def route(state: _State) -> str:
        return "write" if state["violations"] and state["attempts"] <= MAX_REWRITES else END

    graph = StateGraph(_State)
    graph.add_node("write", write)
    graph.add_node("check", check)
    graph.add_edge(START, "write")
    graph.add_edge("write", "check")
    graph.add_conditional_edges("check", route, ["write", END])
    return Conti(**await graph.compile().ainvoke({}))
