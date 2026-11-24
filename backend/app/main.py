"""FastAPI app: POST /ask, POST /ask/stream (SSE), GET /health, GET /stats."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from functools import cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.api.extras import router as extras_router
from app.api.limits import DailyLimiter, LRUCache, client_ip
from app.api.schemas import AskRequest
from app.config import settings
from app.generation.rag import RAG
from app.generation.schemas import AnswerResponse
from app.retrieval.base import Filters


class JsonFormatter(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(r), "level": r.levelname, "msg": r.getMessage()}
        out.update(getattr(r, "extra_fields", {}))
        if r.exc_info:
            out["exc"] = self.formatException(r.exc_info)
        return json.dumps(out)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
log = logging.getLogger("schemesathi")
log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False


@cache
def _rag(corpus: str) -> RAG:
    from app.retrieval.pipeline import build_rag

    return build_rag(corpus=corpus)  # type: ignore[arg-type]


def get_rag(req: AskRequest) -> RAG:
    return _rag(req.corpus)


limiter = DailyLimiter(settings.rate_limit_per_day)
answers = LRUCache(settings.answer_cache_size)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.warmup:
        # Load models + indexes before the first request so it isn't the slow one.
        for corpus in ("sebi", "schemes"):
            if (settings.corpus_dir(corpus) / "bm25_structure").exists():
                _rag(corpus).retrieve("warmup", "hybrid", True, None)
    yield


app = FastAPI(title="SchemeSathi", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(extras_router)


def _key(req: AskRequest) -> str:
    return json.dumps(
        [
            req.corpus,
            req.question.lower(),
            req.mode,
            req.rerank,
            req.filters and req.filters.model_dump(),
        ],
        sort_keys=True,
    )


def _filters(req: AskRequest) -> Filters | None:
    return Filters(**req.filters.model_dump()) if req.filters else None


def rate_limited(request: Request) -> str:
    ip = client_ip(request)
    ok, remaining = limiter.hit(ip)
    if not ok:
        raise HTTPException(
            429, f"Daily limit of {settings.rate_limit_per_day} questions reached. Try tomorrow."
        )
    return ip


def _log(ip: str, req: AskRequest, r: AnswerResponse, cached: bool) -> None:
    log.info(
        "ask",
        extra={
            "extra_fields": {
                "ip": ip,
                "corpus": req.corpus,
                "mode": req.mode,
                "rerank": req.rerank,
                "found": r.found,
                "cached": cached,
                "latency_ms": r.latency_ms,
                "tokens": r.tokens_used,
                "q_len": len(req.question),
            }
        },
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/stats")
def stats(corpus: Literal["sebi", "schemes"] = "sebi") -> dict:
    from app.retrieval.pipeline import bm25

    chunks = bm25("structure", corpus).chunks
    vpath = settings.corpus_dir(corpus) / "index_version.json"
    return {
        "documents": len({c["doc_id"] for c in chunks}),
        "chunks": len(chunks),
        "index_version": json.loads(vpath.read_text("utf-8")) if vpath.exists() else None,
        "model": settings.gemini_model,
    }


@app.post("/ask", response_model=AnswerResponse)
def ask(req: AskRequest, ip: str = Depends(rate_limited), rag: RAG = Depends(get_rag)):
    key = _key(req)
    if (hit := answers.get(key)) is not None:
        _log(ip, req, hit, True)
        return hit
    try:
        r = rag.answer(req.question, req.mode, req.rerank, _filters(req))
    except Exception as e:  # LLM provider failure (quota, bad key, outage)
        log.exception("ask failed")
        busy = getattr(e, "code", None) == 429
        raise HTTPException(
            503, "LLM quota reached, try later." if busy else "Answering service unavailable."
        ) from e
    answers.put(key, r)
    _log(ip, req, r, False)
    return r


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/ask/stream")
def ask_stream(req: AskRequest, ip: str = Depends(rate_limited), rag: RAG = Depends(get_rag)):
    """SSE: `token` events carry text deltas; one final `done` event carries the full
    AnswerResponse (checked citations, latencies). Sent via POST, so clients read it with
    fetch() + a stream reader rather than EventSource."""
    key = _key(req)

    def gen() -> Iterator[str]:
        t = time.perf_counter()
        if (hit := answers.get(key)) is not None:
            yield _sse("token", {"text": hit.answer})
            yield _sse("done", hit.model_dump())
            _log(ip, req, hit, True)
            return
        try:
            for ev in rag.stream(req.question, req.mode, req.rerank, _filters(req)):
                if isinstance(ev, AnswerResponse):
                    answers.put(key, ev)
                    _log(ip, req, ev, False)
                    yield _sse("done", ev.model_dump())
                else:
                    yield _sse("token", {"text": ev})
        except Exception as e:  # stream already started: report in-band, don't drop socket
            log.exception("stream failed after %.0f ms", (time.perf_counter() - t) * 1000)
            yield _sse("error", {"detail": type(e).__name__})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
