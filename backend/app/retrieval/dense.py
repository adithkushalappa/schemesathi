"""Dense retrieval: bge-small embeddings stored in Qdrant with the chunk as payload."""

from __future__ import annotations

import uuid

from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer

from app.retrieval.base import Filters, ScoredChunk, embed_text

# bge v1.5 models expect this instruction on queries only (not on passages).
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def qdrant_client(url: str, api_key: str, path: str) -> QdrantClient:
    """Qdrant server/Cloud when QDRANT_URL is set, else embedded on-disk mode (no Docker)."""
    return QdrantClient(url=url, api_key=api_key or None) if url else QdrantClient(path=path)


def _date_int(d: str) -> int:
    return int(d.replace("-", "")) if d else 0


class DenseRetriever:
    def __init__(self, client: QdrantClient, collection: str, model: SentenceTransformer) -> None:
        self.client = client
        self.collection = collection
        self.model = model

    def build(self, chunks: list[dict], batch_size: int = 32) -> None:
        vecs = self.model.encode(
            [embed_text(c) for c in chunks],
            batch_size=batch_size,
            normalize_embeddings=True,  # cosine == dot product
            show_progress_bar=True,
        )
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(size=vecs.shape[1], distance=models.Distance.COSINE),
        )
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["chunk_id"])),  # stable id per chunk
                vector=v.tolist(),
                payload={**c, "date_int": _date_int(c["date"])},
            )
            for c, v in zip(chunks, vecs, strict=True)
        ]
        for i in range(0, len(points), 256):
            self.client.upsert(self.collection, points[i : i + 256])

    def retrieve(self, query: str, k: int, filters: Filters | None = None) -> list[ScoredChunk]:
        vec = self.model.encode(BGE_QUERY_PREFIX + query, normalize_embeddings=True)
        res = self.client.query_points(
            self.collection, query=vec.tolist(), limit=k, query_filter=_qfilter(filters)
        )
        out = []
        for p in res.points:
            payload = dict(p.payload or {})
            payload.pop("date_int", None)
            out.append(ScoredChunk(payload, float(p.score)))
        return out


def _qfilter(f: Filters | None) -> models.Filter | None:
    if not f or f.empty:
        return None
    must: list[models.FieldCondition] = []
    if f.department:
        must.append(
            models.FieldCondition(
                key="department", match=models.MatchValue(value=f.department.upper())
            )
        )
    if f.date_from or f.date_to:
        must.append(
            models.FieldCondition(
                key="date_int",
                range=models.Range(
                    gte=_date_int(f.date_from) if f.date_from else None,
                    lte=_date_int(f.date_to) if f.date_to else None,
                ),
            )
        )
    return models.Filter(must=must)
