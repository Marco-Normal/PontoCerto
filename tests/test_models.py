import pytest
from pontocerto.models import Candidate, TargetPersona, ScoringModel, WEIGHT_KEYS

def _persona():
    return TargetPersona(summary="x", age_range=(25, 40),
                         income_bracket="media_alta", density_preference="alta")

def _model(weights):
    return ScoringModel(business_type="cafe", target_persona=_persona(),
                        catchment_radius_m=500, weights=weights,
                        competition_stance="demand", category_keywords=["cafe"],
                        context_categories=["office"])

def test_weights_renormalize_to_one():
    m = _model({"footfall": 2, "demographics": 2, "competition": 2, "context_fit": 2})
    assert pytest.approx(sum(m.weights.values()), abs=1e-6) == 1.0
    assert pytest.approx(m.weights["footfall"], abs=1e-6) == 0.25

def test_weights_reject_wrong_keys():
    with pytest.raises(ValueError):
        _model({"footfall": 1.0})

def test_radius_clamped():
    assert _model({k: 1 for k in WEIGHT_KEYS}).catchment_radius_m == 500
    m = ScoringModel(business_type="x", target_persona=_persona(), catchment_radius_m=9000,
                     weights={k: 1 for k in WEIGHT_KEYS}, competition_stance="threat",
                     category_keywords=[], context_categories=[])
    assert m.catchment_radius_m == 1500

def test_candidate_defaults():
    c = Candidate(name="A", lat=-23.5, lon=-46.6)
    assert c.address == ""

def test_zoning_intensity_defaults_to_media():
    m = _model({k: 1 for k in WEIGHT_KEYS})
    assert m.zoning_intensity == "media"

def test_zoning_intensity_accepts_valid_values():
    for val in ("baixa", "media", "alta"):
        m = ScoringModel(
            business_type="x", target_persona=_persona(),
            catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
            competition_stance="threat", category_keywords=[],
            context_categories=[], zoning_intensity=val)
        assert m.zoning_intensity == val


def test_radius_clamped_lower_bound():
    m = ScoringModel(business_type="x", target_persona=_persona(),
                     catchment_radius_m=10, weights={k: 1 for k in WEIGHT_KEYS},
                     competition_stance="threat", category_keywords=[], context_categories=[])
    assert m.catchment_radius_m == 150


def test_weights_zero_sum_raises():
    with pytest.raises(ValueError, match="positive"):
        _model({k: 0 for k in WEIGHT_KEYS})


def test_weights_extra_key_raises():
    bad = {k: 1 for k in WEIGHT_KEYS}
    bad["extra_key"] = 1
    with pytest.raises(ValueError):
        _model(bad)


def test_competition_stance_invalid_raises():
    with pytest.raises(Exception):
        ScoringModel(business_type="x", target_persona=_persona(),
                     catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
                     competition_stance="neutral", category_keywords=[], context_categories=[])


def test_rationale_defaults_empty():
    m = _model({k: 1 for k in WEIGHT_KEYS})
    assert m.rationale == ""
