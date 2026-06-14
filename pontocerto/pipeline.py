from .models import Candidate, ScoringModel, ScoredCandidate
from .data_loader import Dataset
from .engine import score_candidates
from .defaults import build_model_safe
from .providers.factory import get_provider


def _template_verdict(ranked: list[ScoredCandidate], model: ScoringModel) -> str:
    if not ranked:
        return "Sem candidatos para avaliar."
    t = ranked[0]
    return f"{t.candidate.name} lidera ({t.composite:.0f}/100) para {model.business_type}."


def analyze(description: str, candidates: list[Candidate], ds: Dataset,
            provider=None, radius_override: int | None = None
            ) -> tuple[ScoringModel, list[ScoredCandidate], str]:
    provider = provider or get_provider()
    model = build_model_safe(provider, description)
    if radius_override is not None:
        model = model.model_copy(update={"catchment_radius_m": int(radius_override)})
    ranked = score_candidates(candidates, model, ds)
    try:
        verdict = provider.verdict(ranked, model)
    except Exception:
        verdict = _template_verdict(ranked, model)
    return model, ranked, verdict
