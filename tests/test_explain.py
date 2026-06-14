from pontocerto.models import ScoringModel, TargetPersona, WEIGHT_KEYS
from pontocerto.explain import explain_signals, competition_hint, SCORE_NOTE


def _model(stance):
    return ScoringModel(
        business_type="x",
        target_persona=TargetPersona(summary="s", age_range=(25, 40),
                                     income_bracket="media", density_preference="media"),
        catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance=stance, category_keywords=[], context_categories=[])


def test_demand_competition_explains_more_is_better():
    txt = explain_signals(_model("demand"))["competition"].lower()
    assert "mais" in txt and "demanda" in txt
    assert competition_hint(_model("demand")) == "mais = melhor"


def test_threat_competition_explains_less_is_better():
    txt = explain_signals(_model("threat"))["competition"].lower()
    assert "menos" in txt
    assert competition_hint(_model("threat")) == "menos = melhor"


def test_all_four_signals_have_text():
    ex = explain_signals(_model("demand"))
    assert set(ex) == set(WEIGHT_KEYS)
    assert all(v.strip() for v in ex.values())


def test_score_note_mentions_scale():
    assert "0 a 100" in SCORE_NOTE


def test_score_note_mentions_higher_is_better():
    assert "maior" in SCORE_NOTE.lower()


def test_footfall_explanation_mentions_movement():
    ex = explain_signals(_model("demand"))
    assert any(word in ex["footfall"].lower() for word in ("fluxo", "pessoas", "movement", "tráfego"))
