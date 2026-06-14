import os
from .base import LLMProvider
from .mock import MockProvider

def get_provider() -> LLMProvider:
    name = os.environ.get("LLM_PROVIDER", "mock").lower()
    if name == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider()
    if name == "gemini":
        raise NotImplementedError("Gemini provider is a stretch goal; use mock or anthropic")
    return MockProvider()
