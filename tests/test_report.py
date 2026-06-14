import pytest
from pontocerto.engine import score_candidates  # triggers ScoredCandidate.model_rebuild()
from pontocerto.models import (
    Candidate, TargetPersona, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS,
)
from pontocerto.report import generate_html_report


def _model():
    return ScoringModel(
        business_type="cafeteria",
        target_persona=TargetPersona(
            summary="Jovens profissionais 25-40", age_range=(25, 40),
            income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="demand", category_keywords=["cafe"],
        context_categories=["office"],
        rationale="Café depende de fluxo e renda.")


def _scored(name: str, score: float) -> ScoredCandidate:
    return ScoredCandidate(
        candidate=Candidate(name=name, lat=-23.56, lon=-46.69),
        signals=SignalScores(footfall=score, demographics=score,
                             competition=score, context_fit=score),
        contributions={k: score * 0.25 for k in WEIGHT_KEYS},
        composite=score)


def test_returns_html_doctype():
    html = generate_html_report("cafe test", _model(),
                                [_scored("Faria Lima", 80), _scored("Jardins", 60)],
                                "Faria Lima vence.")
    assert html.strip().startswith("<!DOCTYPE html")


def test_contains_description():
    html = generate_html_report("meu negócio especial", _model(),
                                [_scored("Faria Lima", 80)], "ok")
    assert "meu negócio especial" in html


def test_contains_business_type():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 80)], "ok")
    assert "cafeteria" in html.lower()


def test_contains_all_area_names():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 80), _scored("Jardins", 60),
                                 _scored("Santana", 40)], "ok")
    assert "Faria Lima" in html
    assert "Jardins" in html
    assert "Santana" in html


def test_contains_composite_scores():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 87.5), _scored("Jardins", 63.2)],
                                "ok")
    assert "88" in html  # round(87.5)
    assert "63" in html  # round(63.2)


def test_contains_verdict():
    html = generate_html_report("x", _model(), [_scored("A", 70)],
                                "Faria Lima é a melhor escolha.")
    assert "Faria Lima é a melhor escolha." in html


def test_contains_weights():
    html = generate_html_report("x", _model(), [_scored("A", 70)], "ok")
    assert "footfall" in html.lower() or "fluxo" in html.lower()


def test_no_property_section_when_prop_ranked_none():
    html = generate_html_report("x", _model(), [_scored("A", 70)], "ok",
                                selected_area=None, prop_ranked=None)
    assert "Imóveis" not in html


def test_property_section_present_when_prop_ranked_supplied():
    from pontocerto.properties import Property, ScoredProperty
    from pontocerto.models import SignalScores
    prop = Property(id="fl-01", area="Faria Lima", type="loja",
                    address="Av. BFL, 100", lat=-23.56, lon=-46.69,
                    size_m2=80.0, rent_brl=10000.0, rent_per_m2=125)
    sp = ScoredProperty(property=prop,
                        signals=SignalScores(footfall=80, demographics=70,
                                            competition=60, context_fit=50),
                        composite=65.0)
    html = generate_html_report("x", _model(), [_scored("Faria Lima", 87)], "ok",
                                selected_area="Faria Lima", prop_ranked=[sp])
    assert "Faria Lima" in html
    assert "Av. BFL, 100" in html
    assert "10" in html  # part of rent R$10000


def test_valid_utf8_portuguese_chars():
    html = generate_html_report("padaria artesanal", _model(),
                                [_scored("Higienópolis", 75)], "Higienópolis vence.")
    html.encode("utf-8")  # must not raise


def test_zoning_badge_colour_in_html_when_present():
    from pontocerto.zoning import ZoningAssessment
    sc = _scored("Faria Lima", 80)
    sc_with_zone = sc.model_copy(update={"zoning": ZoningAssessment(
        zone_code="ZM", zone_name="Zona Mista", tier="media", feasibility="permitido")})
    html = generate_html_report("x", _model(), [sc_with_zone], "ok")
    assert "#2d7d2d" in html   # permitido = green
    assert "ZM" in html
