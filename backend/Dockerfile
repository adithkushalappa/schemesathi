# Build from the repo root:  docker build -f backend/Dockerfile -t schemesathi-api .
# Needs data/bm25_structure/ and data/index_version.json (run scripts/build_index.py first).

# ---- deps: install wheels into /install ----
FROM python:3.11-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --prefix=/install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY backend/requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

# ---- models: download once at build time so cold starts never hit Hugging Face ----
FROM python:3.11-slim AS models
COPY --from=deps /install /usr/local
ENV HF_HOME=/models
ARG EMBED_MODEL=BAAI/bge-small-en-v1.5
ARG RERANK_MODEL=BAAI/bge-reranker-base
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('${EMBED_MODEL}'); CrossEncoder('${RERANK_MODEL}')"

# ---- runtime ----
FROM python:3.11-slim
RUN useradd --create-home app
WORKDIR /app
COPY --from=deps /install /usr/local
COPY --from=models /models /models
COPY backend/app ./app
COPY data/bm25_structure ./data/bm25_structure
COPY data/index_version.json ./data/index_version.json
ENV HF_HOME=/models HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
    DATA_DIR=/app/data PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
USER app
EXPOSE 8080
# Cloud Run sets $PORT. One worker: models are ~0.6 GB in RAM and must fit in 2 GiB.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
