from typing import Protocol, runtime_checkable
from ..models import ScoringModel, ScoredCandidate

@runtime_checkable
class LLMProvider(Protocol):
    def build_model(self, description: str) -> ScoringModel: ...
    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str: ...
