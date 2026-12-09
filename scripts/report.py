"""평가 결과 표를 낸다. 평가 DB를 읽기만 하고 모델은 부르지 않는다.

  EVAL_DATABASE_URL=... python scripts/report.py                     화면에 출력
  EVAL_DATABASE_URL=... python scripts/report.py --out runs/report.md  파일로도 저장
"""
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from afterwhite.report import render


async def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="평가 결과 표")
    ap.add_argument("--out", type=Path, help="표를 저장할 파일")
    args = ap.parse_args(argv)
    url = os.environ.get("EVAL_DATABASE_URL")
    if not url:
        raise SystemExit("EVAL_DATABASE_URL이 필요해요.")

    import psycopg  # 선택 의존성

    try:
        async with await psycopg.AsyncConnection.connect(url) as conn:
            await conn.set_read_only(True)
            cursor = await conn.execute("SELECT run_id, config FROM eval_runs ORDER BY run_id")
            runs = await cursor.fetchall()
            cursor = await conn.execute("SELECT run_id, case_id, metric, value FROM eval_results")
            results = await cursor.fetchall()
    except psycopg.Error as e:
        raise SystemExit(f"평가 DB를 읽지 못함: {type(e).__name__}") from None

    text = render(runs, results)
    print(text)
    if args.out:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
        except OSError as e:
            raise SystemExit(str(e)) from None


if __name__ == "__main__":
    asyncio.run(main())
