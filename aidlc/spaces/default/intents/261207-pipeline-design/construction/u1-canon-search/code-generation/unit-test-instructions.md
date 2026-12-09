# 단위 시험 안내: u1-canon-search

## 준비

- 설치: `.venv/bin/pip install -e ".[dev,db,llm]"`
- 시험용 DB: `docker run -d --name afterwhite-test-db -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:5433:5432 pgvector/pgvector:pg16`
- 비밀번호 없이 로컬(127.0.0.1)에서만 여는 시험 전용이다.

## 실행

DB 없이 (DB 시험은 건너뜀):

```bash
.venv/bin/python -m pytest -q tests/test_ingest.py tests/test_embeddings.py tests/test_retrieval.py tests/test_persona.py tests/test_broadcast.py
```

DB 포함:

```bash
DATABASE_URL=postgresql://postgres@127.0.0.1:5433/postgres .venv/bin/python -m pytest -q tests/test_ingest.py tests/test_embeddings.py tests/test_retrieval.py tests/test_persona.py tests/test_broadcast.py
```

## 커버리지 목표

비율 목표는 없다. 기존 시험이 모두 통과하고, 새 컴포넌트마다 시험 5~8개와 아래 회귀 시험 두 개가 있어야 한다.

- 숨은 문장을 돌려주는 가짜 사실 공급원을 써도 카드에 들어가지 않는다.
- seed에서 사실이 숨김으로 바뀌면 재적재 때 그 청크가 지워진다.

## 대역

- 임베딩은 `FakeEmbedder`(같은 글이면 같은 벡터, 1024차원). 실제 모델과 API는 부르지 않는다.
- 생성은 기존 `FakeBackend`.
- OpenAI 임베더는 가짜 클라이언트를 주입해 요청 인자만 확인한다.

## 시험 데이터

- `seed/canon.json`, `seed/personas.json`을 읽기만 한다. 바꾸는 시험은 메모리에 복사본을 만든다.
- DB 시험은 임시 스키마를 쓰고 끝나면 그 스키마만 지운다.

## 사람 작성 함수 시험

`@pytest.mark.handwritten`이 붙은 시험은 건너뛴다. 함수를 쓴 뒤 표시를 지우고 DB 포함 명령으로 돌린다.
