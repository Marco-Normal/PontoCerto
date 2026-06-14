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

def test_normalize_minmax_single_element():
    assert normalize_minmax([7.0]) == [50.0]


def test_score_candidates_empty_returns_empty(dataset):
    assert score_candidates([], _model({k: 1 for k in WEIGHT_KEYS}), dataset) == []


def test_score_candidates_single_returns_valid(dataset, two_candidates):
    ranked = score_candidates(two_candidates[:1], _model({k: 1 for k in WEIGHT_KEYS}), dataset)
    assert len(ranked) == 1
    assert 0.0 <= ranked[0].composite <= 100.0


def test_score_candidates_output_sorted_descending(dataset, two_candidates):
    ranked = score_candidates(two_candidates, _model({k: 1 for k in WEIGHT_KEYS}), dataset)
    composites = [s.composite for s in ranked]
    assert composites == sorted(composites, reverse=True)


def test_closeness_target_zero_returns_100():
    from pontocerto.engine import _closeness
    assert _closeness(999.0, 0.0) == 100.0


def test_closeness_clamps_at_zero():
    from pontocerto.engine import _closeness
    # value far above 2*target: 1 - (3000/1500) = -1.0, clamped to 0
    assert _closeness(3000.0, 1000.0) == 0.0


def test_demographics_score_none_attrs_returns_zero(dataset, two_candidates):
    from pontocerto.engine import _demographics_score
    assert _demographics_score(_model({k: 1 for k in WEIGHT_KEYS}), None) == 0.0


def test_demographics_score_low_income_bracket(dataset, two_candidates):
    # "baixa" bracket targets R$1500; sector income of ~7000 should still produce a finite score
    from pontocerto.engine import _demographics_score
    low_model = ScoringModel(
        business_type="test",
        target_persona=TargetPersona(summary="x", age_range=(20, 35),
                                     income_bracket="baixa", density_preference="baixa"),
        catchment_radius_m=300, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="threat", category_keywords=[], context_categories=[])
    score = _demographics_score(low_model, {"median_income": 1500.0, "pop_density": 3000.0, "median_age": 27.5})
    assert score == pytest.approx(100.0, abs=1.0)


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
