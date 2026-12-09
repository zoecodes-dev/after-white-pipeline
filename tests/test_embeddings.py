"""임베더 시험. 실제 모델과 API는 부르지 않는다."""
import asyncio

import pytest

from afterwhite.embeddings import BgeM3Embedder, FakeEmbedder, OpenAIEmbedder, make_embedder


def run(coro):
    return asyncio.run(coro)


class _Item:
    def __init__(self, embedding):
        self.embedding = embedding


class _FakeEmbeddings:
    def __init__(self, dim):
        self.dim, self.kwargs, self.calls = dim, None, 0

    async def create(self, **kwargs):
        self.kwargs, self.calls = kwargs, self.calls + 1

        class _Response:
            data = [_Item([float(i)] * self.dim) for i in range(len(kwargs["input"]))]
        return _Response()


class _FakeClient:
    def __init__(self, dim=1024):
        self.embeddings = _FakeEmbeddings(dim)


def test_fake_embedder_is_deterministic_and_1024_dim():
    a, b, c = run(FakeEmbedder().embed(["비", "비", "눈"]))
    assert len(a) == len(c) == 1024
    assert a == b and a != c
    assert run(FakeEmbedder().embed(["비"]))[0] == a


def test_openai_embedder_asks_for_1024_dimensions():
    client = _FakeClient()
    embedder = OpenAIEmbedder(client=client)
    vectors = run(embedder.embed(["하나", "둘"]))
    assert client.embeddings.kwargs == {"model": "text-embedding-3-small", "input": ["하나", "둘"], "dimensions": 1024}
    assert embedder.name == "text-embedding-3-small"
    assert [v[0] for v in vectors] == [0.0, 1.0]


def test_empty_input_calls_nothing():
    client = _FakeClient()
    assert run(OpenAIEmbedder(client=client).embed([])) == []
    assert client.embeddings.calls == 0


def test_wrong_dimension_is_an_error():
    with pytest.raises(ValueError, match="1024"):
        run(OpenAIEmbedder(client=_FakeClient(dim=3)).embed(["x"]))


def test_bge_m3_normalizes_with_injected_model():
    class _Model:
        def encode(self, texts, normalize_embeddings):
            self.normalize = normalize_embeddings
            return [[0.5] * 1024 for _ in texts]

    model = _Model()
    embedder = BgeM3Embedder(model=model)
    assert run(embedder.embed(["x"])) == [[0.5] * 1024]
    assert model.normalize is True and embedder.name == "bge-m3"


def test_make_embedder_by_name():
    assert make_embedder("bge-m3").name == "bge-m3"   # 만들 때는 모델을 읽지 않는다
    with pytest.raises(ValueError, match="word2vec"):
        make_embedder("word2vec")


def test_bge_m3_uses_ollama_when_env_set(monkeypatch):
    import io
    import json

    from afterwhite import embeddings

    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["body"] = req.full_url, json.loads(req.data)
        return io.BytesIO(json.dumps({"embeddings": [[0.5] * 1024]}).encode())

    monkeypatch.setenv("BGE_M3_BACKEND", "ollama")
    monkeypatch.setattr(embeddings.urllib.request, "urlopen", fake_urlopen)
    assert run(BgeM3Embedder().embed(["x"])) == [[0.5] * 1024]
    assert seen["url"].endswith("/api/embed") and seen["body"] == {"model": "bge-m3", "input": ["x"]}
