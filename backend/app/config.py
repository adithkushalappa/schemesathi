"""All configuration comes from env vars (or .env). Nothing secret is hardcoded."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    scrape_limit: int = 50
    scrape_user_agent: str = "NyayaGPT-research-bot/0.1 (academic RAG project; contact via GitHub)"
    scrape_delay_min: float = 1.0
    scrape_delay_max: float = 2.0
    gemini_api_key: str = ""

    # retrieval
    embed_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "BAAI/bge-reranker-base"
    rerank_enabled: bool = True
    rerank_candidates: int = 30
    rrf_k: int = 60
    fusion_candidates: int = 50
    qdrant_url: str = ""  # empty = embedded Qdrant at data/qdrant (dev, no Docker)
    qdrant_api_key: str = ""

    # generation
    gemini_model: str = "gemini-3.5-flash-lite"
    openrouter_api_key: str = ""  # optional fallback when Gemini errors / hits quota
    openrouter_model: str = "openrouter/free"
    # Cheaper/higher-quota model for drafting eval questions and as the RAGAS judge.
    eval_llm_model: str = "gemini-3.1-flash-lite"
    llm_cache_dir: Path = Path("data/llm_cache")
    top_k: int = 5
    relevance_threshold: float = 0.1  # min reranker score to call the LLM; tuned in eval
    # Notional paid-tier prices (USD per 1M tokens) so cost/query is reported even on free tier.
    price_in_per_m: float = 0.30
    price_out_per_m: float = 2.50

    # api
    cors_origins: str = "http://localhost:3000"  # comma-separated
    rate_limit_per_day: int = 20
    max_question_chars: int = 500
    answer_cache_size: int = 512
    warmup: bool = True

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def metadata_path(self) -> Path:
        return self.data_dir / "metadata.jsonl"


settings = Settings()
