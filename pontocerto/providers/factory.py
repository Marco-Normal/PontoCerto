from .base import LLMProvider
from .mock import MockProvider
from ..config import llm_provider

def get_provider() -> LLMProvider:
    name = llm_provider()
    if name == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider()
    if name == "gemini":
        from .gemini_provider import GeminiProvider
        return GeminiProvider()
    return MockProvider()
