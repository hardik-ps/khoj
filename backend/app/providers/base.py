"""Provider interfaces (see docs/ai-retrieval.md section 6)."""

from dataclasses import dataclass
from typing import Protocol

from app.config import Settings
from app.errors import ProviderNotConfigured


@dataclass
class Message:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(Protocol):
    async def generate(
        self,
        system: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float = 0.2,
    ) -> LLMResult: ...


class EmbeddingProvider(Protocol):
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def require_llm_key(settings: Settings) -> str:
    """Return the LLM API key or raise a clear 503. Never substitute fake output."""
    if not settings.anthropic_api_key:
        raise ProviderNotConfigured("llm")
    return settings.anthropic_api_key
