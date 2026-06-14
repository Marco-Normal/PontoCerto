import pytest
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


# --- factory + Anthropic tests ---
import os
from pontocerto.providers.factory import get_provider

def test_factory_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(get_provider(), MockProvider)

def test_factory_mock_explicit(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert isinstance(get_provider(), MockProvider)

def test_anthropic_parses_tool_output(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    from pontocerto.providers.anthropic_provider import AnthropicProvider
    payload = {"business_type": "cafe",
               "target_persona": {"summary": "x", "age_range": [25, 40],
                                  "income_bracket": "media_alta", "density_preference": "alta"},
               "catchment_radius_m": 500,
               "weights": {"footfall": 0.3, "demographics": 0.25, "competition": 0.15, "context_fit": 0.3},
               "competition_stance": "demand", "category_keywords": ["cafe"],
               "context_categories": ["office"], "rationale": "r"}
    class _Block:  # mimic anthropic tool_use block
        type = "tool_use"; name = "emit_scoring_model"; input = payload
    class _Resp: content = [_Block()]
    class _Msgs:
        def create(self, **kw): return _Resp()
    prov = AnthropicProvider()
    prov.client.messages = _Msgs()  # inject fake
    m = prov.build_model("cafe")
    assert m.weights["footfall"] == pytest.approx(0.3)
