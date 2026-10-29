"""Model API helpers for mentoring conversations."""

from mentor.config import AppConfig
from mentor.llm.anthropic_client import AnthropicClient
from mentor.llm.client import LLMClient


def make_client(cfg: AppConfig, provider: str) -> LLMClient | AnthropicClient:
    """Build the configured provider client."""
    if provider == "deepseek":
        return LLMClient(cfg)
    if provider == "anthropic":
        return AnthropicClient(cfg)
    raise ValueError(f"Unsupported LLM provider: {provider}")
