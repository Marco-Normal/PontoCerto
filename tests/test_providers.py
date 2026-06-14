from pontocerto.models import ScoringModel
from pontocerto.providers.mock import MockProvider

def test_mock_cafe_keyword_weights_footfall_and_context():
    m = MockProvider().build_model("cafeteria artesanal onde profissionais trabalham")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "demand"
    assert m.weights["context_fit"] >= 0.25
    assert "cafe" in m.category_keywords

def test_mock_clothing_keyword_is_retail_context():
    m = MockProvider().build_model("loja de roupas femininas")
    assert any(k in m.context_categories for k in ("mall", "department_store", "clothes"))

def test_mock_verdict_returns_string():
    m = MockProvider().build_model("cafe")
    assert isinstance(MockProvider().verdict([], m), str)
