"""2단계 콘티 초안 만들기. 결과는 runs/conti-<시각>.md. 통과 못 하면 종료 코드 1.

사용 예:
python scripts/draft_conti.py --backend claude --model sonnet [--member otum]
OPENAI_API_KEY=... python scripts/draft_conti.py --backend openai --model <모델>

CLI 구독 백엔드는 본인 테스트 전용이다. 팬 방송 경로와는 이어지지 않는다.
codex·gemini·agy는 앞에 "대사만 쓴다"는 지시를 붙이므로 콘티에는 claude나 API 백엔드가 맞다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from run_eval import BACKENDS, make_backend  # 같은 scripts 폴더

from afterwhite import decisions
from afterwhite.canon import Canon
from afterwhite.guard import Guard
from afterwhite.llm import API_BACKENDS
from afterwhite.persona import load_spec
from afterwhite.production import draft_conti

ROOT = Path(__file__).resolve().parents[1]
DRAFT_TOKENS = 4000  # API 백엔드 기본값 400은 대사용이라 콘티가 잘린다
LIMIT_ARG = {"anthropic": "max_tokens", "openai": "max_output_tokens", "gemini-api": "max_output_tokens"}


def backend_for(name: str, model: str | None):
    if name in API_BACKENDS and model:
        return API_BACKENDS[name](model=model, **{LIMIT_ARG[name]: DRAFT_TOKENS})
    return make_backend(name, model)  # CLI, 그리고 --model 없는 API 안내


async def main(argv: list[str] | None = None, out_dir: Path = ROOT / "runs") -> int:
    seed = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
    spec = load_spec(ROOT / "seed" / "personas.json")
    ap = argparse.ArgumentParser(description="2단계 콘티 초안")
    ap.add_argument("--backend", choices=BACKENDS, default="claude")
    ap.add_argument("--model", help="비우면 각 CLI의 기본 모델")
    ap.add_argument("--member", choices=list(spec["members"]), help="중심 멤버")
    args = ap.parse_args(argv)

    backend = backend_for(args.backend, args.model)  # 쓰기와 판정에 같은 백엔드
    canon = Canon.from_dict(seed)
    if url := os.environ.get("DATABASE_URL"):  # 결정 로그의 원본은 DB. 없으면 seed의 초기값
        import psycopg  # 선택 의존성

        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            canon.decisions = await decisions.load(conn) or canon.decisions
    guard = Guard(canon, spec)
    conti = await draft_conti(guard, seed["stages"], backend, backend, member_id=args.member)

    result = "통과 못 함" if conti.violations else "통과"
    lines = [
        "# 2단계 콘티 초안", "",
        f"- 결과: {result}",
        f"- 시도: {conti.attempts}회",
        f"- 백엔드: {args.backend} {args.model or '(기본 모델)'}",
        "- 검사 범위: 공개 전 내용 언급과 공개 설정과의 모순만 본다. 제작 규칙을 지켰는지는 사람이 확인한다.",
        *(f"- 위반: {v.kind} ({v.detail})" for v in conti.violations),
        "", "---", "", conti.draft, "",
    ]
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"conti-{time.strftime('%Y%m%d-%H%M%S')}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{result} ({conti.attempts}회) → {out}")
    return 1 if conti.violations else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
