from .models import Candidate, ScoringModel, ScoredCandidate
from .data_loader import Dataset
from .engine import score_candidates
from .defaults import build_model_safe
from .providers.factory import get_provider
from .obs import get_logger
from .zoning import assess_zoning
from .geo import make_point_metric

log = get_logger(__name__)


def _template_verdict(ranked: list[ScoredCandidate], model: ScoringModel) -> str:
    if not ranked:
        return "Sem candidatos para avaliar."
    t = ranked[0]
    return f"{t.candidate.name} lidera ({t.composite:.0f}/100) para {model.business_type}."


def analyze(description: str, candidates: list[Candidate], ds: Dataset,
            provider=None, radius_override: int | None = None
            ) -> tuple[ScoringModel, list[ScoredCandidate], str]:
    provider = provider or get_provider()
    log.info("analyze.start", extra={"fields": {
        "description": description[:120],
        "n_candidates": len(candidates),
        "provider": type(provider).__name__,
        "radius_override": radius_override,
    }})
    model = build_model_safe(provider, description)
    if radius_override is not None:
        # Clamp explicitly: model_copy(update=...) bypasses Pydantic validators in v2
        clamped = max(150, min(1500, int(radius_override)))
        model = model.model_copy(update={"catchment_radius_m": clamped})
        log.info("analyze.radius_override",
                 extra={"fields": {"catchment_radius_m": model.catchment_radius_m}})
    ranked = score_candidates(candidates, model, ds)
    if ds.zoning is not None:
        intensity = model.zoning_intensity
        enriched = []
        for sc in ranked:
            pt = make_point_metric(sc.candidate.lat, sc.candidate.lon)
            az = assess_zoning(pt, ds.zoning, intensity)
            enriched.append(sc.model_copy(update={"zoning": az}))
            if az:
                log.info("zoning.assessed", extra={"fields": {
                    "candidate": sc.candidate.name,
                    "zone_code": az.zone_code,
                    "tier": az.tier,
                    "feasibility": az.feasibility,
                }})
        ranked = enriched
    try:
        verdict = provider.verdict(ranked, model)
    except Exception as exc:
        verdict = _template_verdict(ranked, model)
        log.warning("verdict.fallback_template", extra={"fields": {"error": str(exc)}})
    log.info("analyze.result", extra={"fields": {
        "ranking": [{"name": s.candidate.name, "composite": round(s.composite, 1)} for s in ranked],
        "verdict": verdict,
    }})
    return model, ranked, verdict
