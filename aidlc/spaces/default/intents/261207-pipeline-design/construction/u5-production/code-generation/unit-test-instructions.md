# u5-production 시험 실행 안내

## 준비

`pytest`와 `pyproject.toml` 설정은 그대로 쓴다. Step 1에서 `production` extra를 설치한다. DB는 필요 없다.

```bash
uv pip install --python .venv/bin/python -e '.[dev,db,llm,server,production]'
```

## 이 단위의 시험 실행

새 시험 파일이 생기기 전(Step 2):

```bash
.venv/bin/python -m pytest -q tests/test_guard.py
```

이후:

```bash
.venv/bin/python -m pytest -q tests/test_production.py tests/test_guard.py
```

## 시험 범위

| 파일 | 대상 | 개수(약) |
|---|---|---|
| `tests/test_production.py` | 허용 목록, 재작성 루프, 프롬프트 누설, 경로 분리 | 8 |

커버리지 하한은 없다. 기존 시험은 모두 통과해야 한다.

## 가짜와 시험 자료

- 초안·판정 모델: 프롬프트를 기록하는 `FakeBackend`. 실제 API는 부르지 않는다.
- 정본: `seed/`를 읽기만 한다. 숨은 문장은 시험 코드에 베껴 적지 않는다.
- `langgraph`가 없으면 시험을 건너뛴다(`pytest.importorskip`).
