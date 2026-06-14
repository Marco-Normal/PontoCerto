from .models import Candidate, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS
from .data_loader import Dataset
from .geo import make_point_metric, count_points_within, sector_weighted_attrs
from .obs import get_logger
from .zoning import ZoningAssessment  # noqa: F401 — required for ScoredCandidate.model_rebuild()

ScoredCandidate.model_rebuild()

log = get_logger(__name__)

_INCOME_TARGET = {"baixa": 1500.0, "media": 3500.0, "media_alta": 7000.0, "alta": 15000.0}
_DENSITY_TARGET = {"baixa": 3000.0, "media": 9000.0, "alta": 18000.0}


def normalize_minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [50.0] * len(values)
    return [(v - lo) / (hi - lo) * 100.0 for v in values]


def _closeness(value: float, target: float) -> float:
    if target == 0.0:
        return 100.0
    return max(0.0, 1.0 - abs(value - target) / target) * 100.0


def _demographics_score(model: ScoringModel, attrs: dict | None) -> float:
    if not attrs:
        return 0.0
    p = model.target_persona
    income = _closeness(attrs["median_income"], _INCOME_TARGET[p.income_bracket])
    density = _closeness(attrs["pop_density"], _DENSITY_TARGET[p.density_preference])
    mid = (p.age_range[0] + p.age_range[1]) / 2.0
    age = _closeness(attrs["median_age"], mid)
    return (income + density + age) / 3.0


def _raw(candidate: Candidate, model: ScoringModel, ds: Dataset, R: int) -> dict:
    c = make_point_metric(candidate.lat, candidate.lon)
    cat = ds.pois[ds.pois["category"].isin(model.category_keywords)]
    ctx = ds.pois[ds.pois["category"].isin(model.context_categories)]
    attrs = sector_weighted_attrs(ds.sectors, c, R, ["pop_density", "median_income", "median_age"])
    return {
        "poi": count_points_within(ds.pois, c, R),
        "transit": count_points_within(ds.transit, c, R),
        "inter": count_points_within(ds.intersections, c, R),
        "comp": count_points_within(cat, c, R),
        "ctx": count_points_within(ctx, c, R),
        "demo": _demographics_score(model, attrs),
    }


def score_candidates(candidates: list[Candidate], model: ScoringModel, ds: Dataset) -> list[ScoredCandidate]:
    if not candidates:
        return []
    R = model.catchment_radius_m
    raw = [_raw(c, model, ds, R) for c in candidates]
    npoi = normalize_minmax([r["poi"] for r in raw])
    ntra = normalize_minmax([r["transit"] for r in raw])
    nint = normalize_minmax([r["inter"] for r in raw])
    ncomp = normalize_minmax([r["comp"] for r in raw])
    nctx = normalize_minmax([r["ctx"] for r in raw])
    out: list[ScoredCandidate] = []
    for i, cand in enumerate(candidates):
        footfall = 0.4 * npoi[i] + 0.3 * ntra[i] + 0.3 * nint[i]
        competition = (100.0 - ncomp[i]) if model.competition_stance == "threat" else ncomp[i]
        signals = SignalScores(footfall=footfall, demographics=raw[i]["demo"],
                               competition=competition, context_fit=nctx[i])
        sv = signals.model_dump()
        contributions = {k: model.weights[k] * sv[k] for k in WEIGHT_KEYS}
        composite = sum(contributions.values())
        log.debug("score.candidate", extra={"fields": {
            "name": cand.name,
            "footfall": round(footfall, 1),
            "demographics": round(raw[i]["demo"], 1),
            "competition": round(competition, 1),
            "context_fit": round(nctx[i], 1),
            "composite": round(composite, 1),
        }})
        out.append(ScoredCandidate(candidate=cand, signals=signals,
                                   contributions=contributions, composite=composite))
    ranked = sorted(out, key=lambda s: s.composite, reverse=True)
    log.info("score.ranking", extra={"fields": {
        "radius_m": R,
        "order": [{"name": s.candidate.name, "composite": round(s.composite, 1)} for s in ranked],
    }})
    return ranked
