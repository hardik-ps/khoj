"""Provider boundaries. Concrete adapters are added per milestone; nothing here fakes output."""

from app.config import Settings
from app.providers.base import (
    EmbeddingProvider,
    LLMProvider,
    require_llm_key,
)

__all__ = ["EmbeddingProvider", "LLMProvider", "provider_status", "require_llm_key"]


def provider_status(settings: Settings) -> dict[str, bool]:
    """Which external providers have credentials. Used by /health/ready."""
    return {
        "llm": bool(settings.llm_provider and settings.anthropic_api_key),
        "embedding": bool(settings.embedding_provider and settings.embedding_api_key),
        "tiles": bool(settings.tile_provider and settings.tile_api_key),
    }
