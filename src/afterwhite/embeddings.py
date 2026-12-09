"""임베딩 모델 교체 지점. 벡터는 항상 1024차원이고, `name`은 chunks.embed_model에 저장한다."""
from __future__ import annotations

import asyncio
import random
from typing import Protocol

DIM = 1024


class Embedder(Protocol):
    name: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def _checked(vectors: list[list[float]]) -> list[list[float]]:
    if any(len(v) != DIM for v in vectors):
        raise ValueError(f"임베딩이 {DIM}차원이 아님")
    return vectors


class FakeEmbedder:
    """시험용. 같은 글이면 같은 벡터를 낸다."""

    def __init__(self, name: str = "fake"):
        self.name = name

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[rng.uniform(-1, 1) for _ in range(DIM)] for rng in map(random.Random, texts)]


class BgeM3Embedder:
    """로컬 모델. `pip install -e ".[local]"`이 필요하고, 첫 호출 때 모델을 읽는다."""

    name = "bge-m3"

    def __init__(self, model=None):
        self._model = model

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # 선택 의존성

            self._model = SentenceTransformer("BAAI/bge-m3")
        return [[float(x) for x in v] for v in self._model.encode(texts, normalize_embeddings=True)]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        # 계산이 이벤트 루프를 막지 않게 스레드에서 돌린다
        return _checked(await asyncio.to_thread(self._encode, texts))


class OpenAIEmbedder:
    def __init__(self, model: str = "text-embedding-3-small", client=None):
        if client is None:
            import openai  # 선택 의존성

            client = openai.AsyncOpenAI()
        self.client = client
        self.name = model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = await self.client.embeddings.create(model=self.name, input=texts, dimensions=DIM)
        return _checked([d.embedding for d in response.data])


def make_embedder(name: str) -> Embedder:
    """설정값 EMBEDDER: bge-m3 | openai."""
    if name == "bge-m3":
        return BgeM3Embedder()
    if name == "openai":
        return OpenAIEmbedder()
    raise ValueError(f"알 수 없는 임베더: {name}")
