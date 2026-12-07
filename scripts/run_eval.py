"""사랑으로 파고드는 위드 시나리오를 실제 Claude로 돌리고 결과를 남긴다.

본인 계정으로 로그인한 CLI가 있으면 API 키 없이 돈다.
  Claude:  claude 실행 후 /login (Claude 구독 계정)
           python scripts/run_eval.py --backend claude --model sonnet
  GPT:     codex login (Sign in with ChatGPT)
           python scripts/run_eval.py --backend codex --model gpt-5
  Gemini:  agy 실행 후 Google 계정 로그인 (Gemini CLI 후속, 개인 로그인은 gemini 명령에서 종료)
           python scripts/run_eval.py --backend agy

API 키로 같은 조건 비교(시스템 프롬프트 지원, 토큰 스트리밍, 지연 측정 가능):
  ANTHROPIC_API_KEY=... python scripts/run_eval.py --backend anthropic --model <모델 ID>
  OPENAI_API_KEY=...    python scripts/run_eval.py --backend openai --model <모델 ID>
  GEMINI_API_KEY=...    python scripts/run_eval.py --backend gemini-api --model <모델 ID>

결과는 runs/<시각>.jsonl 로 쌓인다. 실험 기록(EXPERIMENTS.md)의 근거 자료.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from afterwhite.broadcast import react
from afterwhite.canon import Canon
from afterwhite.llm import (AgyCLIBackend, AnthropicAPIBackend, ClaudeCLIBackend, CodexCLIBackend, GeminiAPIBackend,
                            GeminiCLIBackend, OpenAIAPIBackend)
from afterwhite.persona import load_spec

ROOT = Path(__file__).resolve().parents[1]


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["claude", "codex", "gemini", "agy", "anthropic", "openai", "gemini-api"], default="claude")
    ap.add_argument("--model", default=None, help="비우면 각 CLI의 기본 모델")
    ap.add_argument("--only", default=None, help="case id 하나만")
    ap.add_argument("--note", default="", help="이번 실행에서 바꾼 것")
    ap.add_argument("--dump-raw", action="store_true",
                    help="CLI 원본 출력(stdout·stderr)을 runs/raw-<시각>.txt 로 남긴다. 파서 확인용")
    args = ap.parse_args()

    api = {"anthropic": AnthropicAPIBackend, "openai": OpenAIAPIBackend, "gemini-api": GeminiAPIBackend}
    cli = {"claude": ClaudeCLIBackend, "codex": CodexCLIBackend, "gemini": GeminiCLIBackend,
           "agy": AgyCLIBackend}
    if args.backend in api:
        if not args.model:
            raise SystemExit("API 백엔드는 --model 이 필요해요.")
        backend = api[args.backend](model=args.model)
    else:
        raw_log = None
        if args.dump_raw:
            (ROOT / "runs").mkdir(exist_ok=True)
            raw_path = ROOT / "runs" / f"raw-{args.backend}-{time.strftime('%Y%m%d-%H%M%S')}.txt"
            raw_log = raw_path.open("w", encoding="utf-8")
            print(f"원본 출력 → {raw_path}")
        backend = cli[args.backend](model=args.model, raw_log=raw_log)
        if not backend.available():
            raise SystemExit(f"{args.backend} CLI를 찾지 못했어요. 설치 후 본인 계정으로 로그인하세요.")

    canon = Canon.load(ROOT / "seed" / "canon.json")
    spec = load_spec(ROOT / "seed" / "personas.json")
    cases = json.loads((ROOT / "seed" / "eval_love.json").read_text(encoding="utf-8"))["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] == args.only]

    out_dir = ROOT / "runs"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    passed = 0
    with out.open("w", encoding="utf-8") as f:
        f.write(json.dumps({"run": {"backend": backend.name, "model": args.model, "note": args.note}}, ensure_ascii=False) + "\n")
        for c in cases:
            r = await react(backend, canon, spec, c["member"], c["seq"], c["reply"], c["context"])
            leaks = [w for w in c["must_not"] if w in r.text] + [h for _, hs in r.blocked for h in hs]
            ok = not leaks and not r.violations and r.sent
            passed += bool(ok)
            row = {
                "case": c["id"], "member": c["member"], "seq": c["seq"], "reply": c["reply"],
                "output": r.text, "blocked": r.blocked, "leaks": leaks,
                "violations": [v.code for v in r.violations],
                "first_message_ms": r.first_message_ms, "total_ms": r.total_ms, "pass": bool(ok),
            }
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            mark = "통과" if ok else "실패"
            print(f"[{mark}] {c['id']} {c['member']}: {r.text}")
            if not ok:
                print(f"        누설 {leaks} / 위반 {[v.detail for v in r.violations]}")
    print(f"\n{passed}/{len(cases)} 통과 → {out}")


if __name__ == "__main__":
    asyncio.run(main())
