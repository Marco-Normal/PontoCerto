import pytest
from pontocerto.models import TargetPersona, ScoringModel, WEIGHT_KEYS
from pontocerto.engine import normalize_minmax, score_candidates

def _model(weights, stance="demand", radius=300):
    return ScoringModel(
        business_type="cafe",
        target_persona=TargetPersona(summary="x", age_range=(25, 40),
                                     income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=radius, weights=weights, competition_stance=stance,
        category_keywords=["cafe"], context_categories=["office"])

def test_normalize_minmax_basic():
    assert normalize_minmax([0, 5, 10]) == [0.0, 50.0, 100.0]

def test_normalize_minmax_all_equal_is_neutral():
    assert normalize_minmax([7, 7]) == [50.0, 50.0]

def test_busy_candidate_wins_on_footfall(dataset, two_candidates):
    ranked = score_candidates(two_candidates, _model({"footfall": 1, "demographics": 0,
                              "competition": 0, "context_fit": 0}), dataset)
    assert ranked[0].candidate.name == "A"
    assert ranked[0].signals.footfall > ranked[1].signals.footfall

def test_competition_stance_inverts(dataset, two_candidates):
    w = {"footfall": 0, "demographics": 0, "competition": 1, "context_fit": 0}
    demand = score_candidates(two_candidates, _model(w, stance="demand"), dataset)
    threat = score_candidates(two_candidates, _model(w, stance="threat"), dataset)
    assert demand[0].candidate.name == "A"   # more cafes = better under demand
    assert threat[0].candidate.name == "B"   # fewer cafes = better under threat

def test_contributions_sum_to_composite(dataset, two_candidates):
    ranked = score_candidates(two_candidates, _model({k: 1 for k in WEIGHT_KEYS}), dataset)
    for sc in ranked:
        assert pytest.approx(sum(sc.contributions.values()), abs=1e-6) == sc.composite

def test_scored_candidate_zoning_field_defaults_none(dataset, two_candidates):
    from pontocerto.models import TargetPersona, ScoringModel, WEIGHT_KEYS
    model = ScoringModel(
        business_type="cafe",
        target_persona=TargetPersona(summary="x", age_range=(25, 40),
                                     income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=300, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="demand", category_keywords=["cafe"], context_categories=["office"])
    ranked = score_candidates(two_candidates, model, dataset)
    assert all(s.zoning is None for s in ranked)
