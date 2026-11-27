"""
ResearchFlow Server — Configuration
Pydantic Settings model for validated, type-safe configuration.
Groq-only LLM provider.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings

# Resolve the .env file relative to the backend directory
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file."""

    # Groq LLM
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = ""  # no default on purpose: set it in backend/.env

    # Log detail for the new code in citecheck/ (INFO, or DEBUG for more)
    CITECHECK_LOG_LEVEL: str = "INFO"
    # Optional contact email for Crossref's polite pool (never logged)
    CITECHECK_CONTACT_EMAIL: str = ""

    # Search
    SEMANTIC_SCHOLAR_API_KEY: str = ""
    MAX_PAPERS: int = 10

    # RAG
    MAX_CHUNKS: int = 5
    VECTOR_STORE_PATH: str = str(_BACKEND_DIR / "data" / "faiss_index")
    EMBED_MODEL: str = "all-mpnet-base-v2"
    RERANK_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Pipeline
    DEEP_RESEARCH: bool = False  # download full PDFs
    MAX_REFINEMENT_LOOPS: int = 1
    CONFIDENCE_THRESHOLD: float = 0.7

    # Sessions
    MAX_SESSIONS: int = 20

    model_config = {
        "env_file": str(_ENV_FILE),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    # LLM Factory
    def get_llm(self, temperature: float = 0.3):
        """Return a LangChain ChatGroq instance."""
        from langchain_groq import ChatGroq

        api_key = self.GROQ_API_KEY.strip().strip('"').strip("'")
        if not api_key:
            raise ValueError(
                "GROQ_API_KEY is not set. Add it to backend/.env or set the environment variable."
            )

        model = self.GROQ_MODEL.strip().strip('"').strip("'")
        if not model:
            raise ValueError(
                "GROQ_MODEL is not set. Add it to backend/.env or set the environment variable."
            )

        return ChatGroq(
            model=model,
            api_key=api_key,
            temperature=temperature,
        )


def real_value(value: str, email: bool = False) -> str:
    """The value, or "" when it is empty or still a template placeholder
    (contains "your_" or "_here", or is shorter than 10 characters; an email
    must also contain "@"). Used for optional keys, so that a placeholder
    copied from env.example is never sent as a key."""
    value = (value or "").strip().strip('"').strip("'")
    lowered = value.lower()
    if not value or "your_" in lowered or "_here" in lowered or len(value) < 10:
        return ""
    if email and "@" not in value:
        return ""
    return value


@lru_cache()
def get_settings() -> Settings:
    """Cached singleton settings instance."""
    return Settings()


# Convenience alias
settings = get_settings()
