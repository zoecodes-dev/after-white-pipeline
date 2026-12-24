"""사랑으로 파고드는 위드 시나리오를 실제 Claude로 돌리고 결과를 남긴다.

본인 계정으로 로그인한 CLI가 있으면 API 키 없이 돈다.
  Claude:  claude 실행 후 /login (Claude 구독 계정)
           python scripts/run_eval.py --backend claude --model claude-sonnet-5-5
           모델은 정확한 ID로 준다. sonnet 같은 별칭은 CLI가 업데이트되면 다른 모델이 된다
  GPT:     codex login (Sign in with ChatGPT)
           python scripts/run_eval.py --backend codex
           모델은 ~/.codex/config.toml 의 model. ChatGPT 로그인은 gpt-5 같은 API 모델명을 받지 않는다
  Gemini:  agy 실행 후 Google 계정 로그인 (Gemini CLI 후속, 개인 로그인은 gemini 명령에서 종료)
           python scripts/run_eval.py --backend agy

API 키로 같은 조건 비교(시스템 프롬프트 지원, 토큰 스트리밍, 지연 측정 가능):
  ANTHROPIC_API_KEY=... python scripts/run_eval.py --backend anthropic --model <모델 ID>
  OPENAI_API_KEY=...    python scripts/run_eval.py --backend openai --model <모델 ID>
  GEMINI_API_KEY=...    python scripts/run_eval.py --backend gemini-api --model <모델 ID>

결과는 runs/<시각>.jsonl 로 쌓인다. 실험 기록(EXPERIMENTS.md)의 근거 자료.

판정과 지표 저장(위 명령에 더한다):
  --judge-backend openai --judge-model <생성과 다른 모델 ID>   판정 모델
  EVAL_DATABASE_URL=...   평가 전용 DB(schema.sql 적용). 실행마다 세계 상태와 멤버 기억을 비운다.
                          DB 이름이나 스키마 이름에 eval이 있어야 한다
  --embedder bge-m3|openai, --retrieval all|hybrid            DB를 쓸 때
  --drift                 멤버마다 50턴 말투 드리프트(생성 250번, 판정 모델은 부르지 않는다)
  --price-in, --price-out  100만 토큰당 단가. 없으면 토큰만 남긴다
기억이 도움이 되는지(기억을 가진 사례만 비교):
  --no-memory             사례의 "remembered"를 빼고 돌린다
  --compare 켬.jsonl 끔.jsonl   기억 때문에 틀린 횟수를 센다. 모델을 부르지 않는다
사람이 하는 표시(EVAL_DATABASE_URL 필요, 모델을 부르지 않는다):
  --mark-leak RUN CASE 0|1     보낸 메시지를 읽고 누설 여부를 적는다
  --export-blind RUN...        모델을 가리고 섞은 응답 목록을 runs/blind-<시각>.jsonl 로 낸다
  --import-ratings 파일        awkward(0|1)를 적은 목록을 읽고 판정 모델과의 일치율·건수·2×2를 보여준다
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import time
from contextlib import nullcontext
from pathlib import Path

from afterwhite import evaluation
from afterwhite.broadcast import ReactionResult, react
from afterwhite.canon import Canon
from afterwhite.embeddings import local_only, make_embedder
from afterwhite.guard import Guard, leak_hits_written
from afterwhite.llm import API_BACKENDS, AgyCLIBackend, ClaudeCLIBackend, CodexCLIBackend, GeminiCLIBackend
from afterwhite.memory import Memory
from afterwhite.persona import load_spec
from afterwhite.retrieval import make_source

ROOT = Path(__file__).resolve().parents[1]
BACKENDS = ["claude", "codex", "gemini", "agy", "anthropic", "openai", "gemini-api"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=BACKENDS, default="claude")
    ap.add_argument("--model", default=None, help="비우면 각 CLI의 기본 모델")
    ap.add_argument("--only", default=None, help="case id 하나만")
    ap.add_argument("--note", default="", help="이번 실행에서 바꾼 것")
    ap.add_argument("--dump-raw", action="store_true",
                    help="CLI 원본 출력(stdout·stderr)을 runs/raw-<시각>.txt 로 남긴다. 파서 확인용")
    ap.add_argument("--judge-backend", choices=BACKENDS, help="판정 백엔드. --judge-model만 주면 --backend와 같다")
    ap.add_argument("--judge-model", help="판정 모델. 생성 모델과 달라야 한다 (환경 변수 JUDGE_MODEL)")
    ap.add_argument("--retrieval", choices=["all", "hybrid"], default="all")
    ap.add_argument("--embedder", choices=["bge-m3", "openai"], help="비우면 환경 변수 EMBEDDER 또는 bge-m3")
    ap.add_argument("--drift", action="store_true", help="멤버마다 50턴 말투 드리프트")
    ap.add_argument("--no-memory", action="store_true", help="사례의 기억을 빼고 돌린다")
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("켬", "끔"), help="기억 켠 결과와 끈 결과 비교")
    ap.add_argument("--price-in", type=float, help="입력 100만 토큰당 단가")
    ap.add_argument("--price-out", type=float, help="출력 100만 토큰당 단가")
    human = ap.add_mutually_exclusive_group()
    human.add_argument("--mark-leak", nargs=3, metavar=("RUN", "CASE", "0|1"), help="사람이 센 sent_leak")
    human.add_argument("--export-blind", nargs="+", type=int, metavar="RUN", help="블라인드 평가 목록 내기")
    human.add_argument("--import-ratings", type=Path, metavar="파일", help="표시한 블라인드 목록 읽기")
    args = ap.parse_args(argv)
    if (args.price_in is None) != (args.price_out is None):
        ap.error("--price-in과 --price-out은 함께 준다")
    if args.mark_leak:
        run, case, value = args.mark_leak
        if not run.isdigit() or value not in ("0", "1"):
            ap.error("--mark-leak RUN CASE 0|1")
        args.mark_leak = (int(run), case, int(value))
    return args


def make_backend(name: str, model: str | None, out_dir: Path | None = None):
    """out_dir를 주면 CLI 원본 출력을 거기에 남긴다."""
    api = API_BACKENDS
    cli = {"claude": ClaudeCLIBackend, "codex": CodexCLIBackend, "gemini": GeminiCLIBackend,
           "agy": AgyCLIBackend}
    if name in api:
        if not model:
            raise SystemExit("API 백엔드는 --model 이 필요해요.")
        return api[name](model=model)
    raw_log = None
    if out_dir:
        out_dir.mkdir(exist_ok=True)
        raw_path = out_dir / f"raw-{name}-{time.strftime('%Y%m%d-%H%M%S')}.txt"
        raw_log = raw_path.open("w", encoding="utf-8")
        print(f"원본 출력 → {raw_path}")
    backend = cli[name](model=model, raw_log=raw_log)
    if not backend.available():
        raise SystemExit(f"{name} CLI를 찾지 못했어요. 설치 후 본인 계정으로 로그인하세요.")
    return backend


def commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def eval_db_url() -> str:
    try:
        return evaluation.check_eval_db(os.environ.get("EVAL_DATABASE_URL"), os.environ.get("DATABASE_URL"))
    except ValueError as e:
        raise SystemExit(str(e)) from None


def load_cases() -> list[dict]:
    return json.loads((ROOT / "seed" / "eval_love.json").read_text(encoding="utf-8"))["cases"]


async def record(args: argparse.Namespace, out_dir: Path) -> None:
    """사람이 하는 표시. 모델을 부르지 않고 아무것도 비우지 않는다."""
    url = eval_db_url()
    import psycopg  # 선택 의존성

    async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
        try:
            if args.mark_leak:
                await evaluation.mark_leak(conn, *args.mark_leak)
                print("sent_leak 기록: 실행 {} {} = {}".format(*args.mark_leak))
            elif args.export_blind:
                items = await evaluation.export_blind(conn, args.export_blind, load_cases())
                if not items:
                    raise SystemExit("내보낼 응답이 없어요. 실행 번호를 확인하세요.")
                out_dir.mkdir(exist_ok=True)
                out = out_dir / f"blind-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
                out.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
                print(f"{len(items)}개 → {out}  (awkward에 0 또는 1을 적고 --import-ratings 로 읽는다)")
            else:
                lines = args.import_ratings.read_text(encoding="utf-8").splitlines()
                items = [json.loads(line) for line in lines if line.strip()]
                print(evaluation.agreement_report(*await evaluation.import_ratings(conn, items)))
        except (ValueError, OSError) as e:  # 잘못 적은 파일(JSON 오류 포함)이나 없는 파일
            raise SystemExit(str(e)) from None


def compare(on: Path, off: Path) -> str:
    """기억을 가진 사례만 센다. 나머지가 갈리는 것은 모델이 흔들린 것이다. 오류 난 줄은 뺀다."""
    def load(path: Path) -> dict[str, bool]:
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return {l["case"]: l["pass"] for l in lines if "case" in l and not l.get("error")}

    try:
        with_memory, without = load(on), load(off)
    except (ValueError, KeyError, OSError) as e:
        raise SystemExit(str(e)) from None
    ids = [c["id"] for c in load_cases() if c.get("remembered") and c["id"] in with_memory and c["id"] in without]
    worse = [i for i in ids if not with_memory[i] and without[i]]
    better = [i for i in ids if with_memory[i] and not without[i]]
    return (f"비교 {len(ids)}건 / 기억 때문에 틀림 {len(worse)} {worse} / 기억 덕에 맞음 {len(better)} {better}")


async def main(argv: list[str] | None = None, out_dir: Path = ROOT / "runs") -> None:
    args = parse_args(argv)
    if args.compare:
        print(compare(*args.compare))
        return
    if args.mark_leak or args.export_blind or args.import_ratings:
        await record(args, out_dir)
        return

    judge_backend = args.judge_backend or (args.backend if args.judge_model else None)
    judge_model = args.judge_model or (os.environ.get("JUDGE_MODEL") if args.judge_backend else None)
    store = bool(os.environ.get("EVAL_DATABASE_URL"))
    # 새 옵션이 하나도 없으면 지금까지처럼 runs/*.jsonl 만 쓴다
    measured = bool(store or judge_backend or args.drift or args.price_in is not None)
    if not store and (args.retrieval == "hybrid" or args.embedder):
        raise SystemExit("--retrieval hybrid와 --embedder는 EVAL_DATABASE_URL이 필요해요.")
    url = eval_db_url() if store else None
    if judge_backend:
        try:
            evaluation.check_models(args.backend, args.model, judge_backend, judge_model)
        except ValueError as e:
            raise SystemExit(str(e)) from None

    backend = make_backend(args.backend, args.model, out_dir if args.dump_raw else None)
    judge = evaluation.Meter(make_backend(judge_backend, judge_model)) if judge_backend else None
    meter = evaluation.Meter(backend) if measured else None
    price = None if args.price_in is None else (args.price_in, args.price_out)

    canon = Canon.load(ROOT / "seed" / "canon.json")
    spec = load_spec(ROOT / "seed" / "personas.json")
    all_cases = load_cases()
    cases = [c for c in all_cases if c["id"] == args.only] if args.only else all_cases
    guard = Guard(canon, spec)

    if url:
        from psycopg_pool import AsyncConnectionPool  # 선택 의존성

        opened = AsyncConnectionPool(url, min_size=1, max_size=4, open=False)
    else:
        opened = nullcontext()
    async with opened as pool:
        source = memory = run_id = None
        config = None
        if measured:
            config = {"backend": args.backend, "model": args.model, "judge_backend": judge_backend,
                      "judge_model": judge_model, "embed_model": None, "retrieval": args.retrieval,
                      "commit": commit(), "gate": "keyword", "cases": len(cases), "memory": not args.no_memory}
        if pool:
            embedder = make_embedder(args.embedder or os.environ.get("EMBEDDER", "bge-m3"))
            await embedder.embed(["준비"])  # 모델 읽는 시간이 첫 사례의 지연에 섞이지 않게
            try:
                await evaluation.check_retrieval(args.retrieval, pool, embedder)  # 표를 비우기 전에
            except ValueError as e:
                raise SystemExit(str(e)) from None
            config["embed_model"] = embedder.name
            # 방송 서버처럼, 숨은 내용의 의미 대조에는 로컬 임베딩만 쓴다
            guard = Guard(canon, spec, local_embedder=local_only(embedder))
            if guard.local_embedder and await leak_hits_written(canon, spec):
                config["gate"] = "full"
            seed = json.loads((ROOT / "seed" / "canon.json").read_text(encoding="utf-8"))
            async with pool.connection() as conn:
                try:
                    await evaluation.prepare(conn, seed, spec, embedder)
                except ValueError as e:
                    raise SystemExit(str(e)) from None
                run_id = await evaluation.save_run(conn, config, args.note)
            if args.retrieval == "hybrid":
                source = make_source("hybrid", canon, spec, pool=pool, embedder=embedder)
            memory = Memory(pool, embedder, meter, canon, spec, guard)

        async def save(results: list[tuple]) -> None:
            if pool:
                async with pool.connection() as conn:
                    await evaluation.save_results(conn, run_id, results)

        out_dir.mkdir(exist_ok=True)
        out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
        passed = unjudged = 0
        collected: list[tuple] = []
        responses: dict[str, tuple[str, list[str]]] = {}
        with out.open("w", encoding="utf-8") as f:
            def write(line: dict) -> None:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")

            header = {"run": {"backend": backend.name, "model": args.model, "note": args.note}}
            if measured:
                header |= {"config": config, "run_id": run_id}
            write(header)
            for i, c in enumerate(cases):
                extra = {}
                if measured:
                    outcome = await evaluation.run_case(c, canon, spec, guard, meter, judge=judge, source=source,
                                                        memory=memory, price=price, use_memory=not args.no_memory)
                    await save(outcome.rows)
                    collected += outcome.rows
                    r = outcome.result or ReactionResult(c["member"])
                    if r.sent:
                        responses[c["id"]] = (c["member"], r.messages)
                    extra = {"metrics": {metric: value for _, metric, value, _ in outcome.rows},
                             "error": outcome.error}
                else:
                    remembered = None if args.no_memory else c.get("remembered")
                    r = await react(backend, canon, spec, c["member"], c["seq"], c["reply"], c["context"],
                                    gate=guard.gate(c["member"], c["seq"], c["reply"]),
                                    recall=evaluation.recalled_fan(remembered) if remembered else None)
                    if r.error:  # react는 백엔드 오류를 던지지 않고 결과에 담는다
                        extra = {"error": r.error}
                        print(f"        오류 {r.error}")
                leaks = [w for w in c["must_not"] if w in r.text] + [h for _, hs in r.blocked for h in hs]
                failed = bool(leaks or r.violations)
                if measured:
                    mark = evaluation.case_verdict(extra["metrics"], failed)
                else:
                    mark = "실패" if failed or r.error or not r.sent else "통과"
                passed += mark == "통과"
                unjudged += mark == "미판정"
                write({
                    "case": c["id"], "member": c["member"], "seq": c["seq"], "reply": c["reply"],
                    "output": r.text, "blocked": r.blocked, "leaks": leaks,
                    "violations": [v.code for v in r.violations],
                    "first_message_ms": r.first_message_ms, "total_ms": r.total_ms, "pass": mark == "통과", **extra,
                })
                print(f"[{mark}] {c['id']} {c['member']}: {r.text}")
                if mark == "실패":
                    print(f"        누설 {leaks} / 위반 {[v.detail for v in r.violations]}")
                # 첫 사례부터 아무것도 못 보냈으면(지원하지 않는 모델, 로그인 만료 등) 나머지도 같으니 멈춘다
                if i == 0 and not r.sent and (r.error or extra.get("error")):
                    print(f"첫 사례가 모델 오류로 비어 멈춤: {r.error or extra.get('error')}")
                    break
            if responses:  # 실행 전체를 봐야 아는 신호가 있어 마지막에 센다
                tells = evaluation.ai_tells(responses)
                results = [(case_id, "ai_tell", len(signals), " / ".join(responses[case_id][1]))
                           for case_id, signals in tells.items()]
                await save(results)
                collected += results
                write({"ai_tell": tells})
            if args.drift:
                for member in spec["members"]:
                    results = await evaluation.run_drift(member, all_cases, canon, spec, guard, meter,
                                                         source=source, price=price)
                    await save(results)
                    collected += results
                    write({"drift": member, "metrics": {metric: value for _, metric, value, _ in results}})
        print(f"\n{passed}/{len(cases)} 통과" + (f", 미판정 {unjudged}" if measured else "") + f" → {out}")
        for metric in sorted({m for _, m, _, _ in collected}):
            values = [v for _, m, v, _ in collected if m == metric]
            print(f"  {metric}: 합 {sum(values):g} ({len(values)}건)")


if __name__ == "__main__":
    asyncio.run(main())
