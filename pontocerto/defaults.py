from .models import ScoringModel
from .providers.mock import MockProvider
from .obs import get_logger

log = get_logger(__name__)


def default_model_for(description: str) -> ScoringModel:
    """Deterministic category-default (reuses MockProvider's keyword logic)."""
    return MockProvider().build_model(description)


def _log_model(event: str, source: str, model: ScoringModel) -> None:
    log.info(event, extra={"fields": {
        "source": source,
        "business_type": model.business_type,
        "weights": {k: round(v, 3) for k, v in model.weights.items()},
        "catchment_radius_m": model.catchment_radius_m,
        "competition_stance": model.competition_stance,
        "rationale": model.rationale,
    }})


def build_model_safe(provider, description: str) -> ScoringModel:
    """Call provider.build_model; retry once; fall back to category-default."""
    for attempt in range(2):
        try:
            model = provider.build_model(description)
            _log_model("model.built", type(provider).__name__, model)
            return model
        except Exception as exc:
            log.warning("model.attempt_failed",
                        extra={"fields": {"attempt": attempt, "error": str(exc)}})
            if attempt == 1:
                model = default_model_for(description)
                _log_model("model.fallback_default", "category-default", model)
                return model
    return default_model_for(description)  # unreachable, satisfies type checkers
