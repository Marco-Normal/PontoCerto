from .models import ScoringModel
from .providers.mock import MockProvider

def default_model_for(description: str) -> ScoringModel:
    """Deterministic category-default (reuses MockProvider's keyword logic)."""
    return MockProvider().build_model(description)

def build_model_safe(provider, description: str) -> ScoringModel:
    """Call provider.build_model; retry once; fall back to category-default."""
    for attempt in range(2):
        try:
            return provider.build_model(description)
        except Exception:
            if attempt == 1:
                return default_model_for(description)
    return default_model_for(description)  # unreachable, satisfies type checkers
