"""공용 시험 준비.

- `db_url`: 임시 스키마에 schema.sql을 적용한 접속 문자열. 끝나면 그 스키마만 지운다.
  DATABASE_URL이 없으면 건너뛰고, CI에서는 실패한다(누설 관련 SQL 시험이 조용히 빠지지 않게).
- `handwritten` 표시 시험은 건너뛴다. 사람이 함수를 쓴 뒤 표시를 지운다.
"""
import os
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def pytest_collection_modifyitems(items):
    for item in items:
        if "db_url" in item.fixturenames:
            item.add_marker(pytest.mark.db)
        if item.get_closest_marker("handwritten"):
            item.add_marker(pytest.mark.skip(reason="사람이 쓰는 함수: 본문을 쓴 뒤 handwritten 표시를 지운다"))


@pytest.fixture
def db_url():
    url = os.environ.get("DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("CI에서는 DATABASE_URL이 필요하다")
        pytest.skip("DATABASE_URL 없음")

    if not os.environ.get("CI"):
        pytest.importorskip("psycopg", reason="db extra 없음")
    import psycopg
    from psycopg.conninfo import make_conninfo

    schema = f"test_{uuid.uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as conn:
        # 확장은 public에 둔다. 임시 스키마에 만들면 스키마를 지울 때 함께 사라진다.
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public")
        conn.execute(f"CREATE SCHEMA {schema}")
        try:
            conn.execute(f"SET search_path TO {schema}, public")
            conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            yield make_conninfo(url, options=f"-c search_path={schema},public")
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
