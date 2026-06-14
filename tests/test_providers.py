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

def test_mock_restaurant_branch():
    m = MockProvider().build_model("restaurante italiano com ambiente moderno")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "demand"
    assert any(k in m.context_categories for k in ("office", "tourism", "hotel"))


def test_mock_gym_branch():
    m = MockProvider().build_model("academia de crossfit e musculação")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "threat"
    assert m.zoning_intensity == "media"


def test_mock_pharmacy_branch():
    m = MockProvider().build_model("farmácia de manipulação e drogaria")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "threat"
    assert m.zoning_intensity == "baixa"


def test_mock_bakery_branch():
    m = MockProvider().build_model("padaria artesanal e confeitaria")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "threat"
    assert m.zoning_intensity == "baixa"


def test_mock_generic_fallback():
    m = MockProvider().build_model("algum negócio sem categoria reconhecida xyzxyz")
    assert isinstance(m, ScoringModel)
    assert m.business_type == "negócio genérico"
    assert m.competition_stance == "threat"


def test_mock_verdict_with_ranked(two_candidates):
    # Import engine to trigger ScoredCandidate.model_rebuild() for the ZoningAssessment forward ref
    from pontocerto.engine import score_candidates  # noqa: F401
    from pontocerto.models import SignalScores, ScoredCandidate
    sc = ScoredCandidate(
        candidate=two_candidates[0],
        signals=SignalScores(footfall=80, demographics=70, competition=60, context_fit=50),
        contributions={k: 0.25 for k in ("footfall", "demographics", "competition", "context_fit")},
        composite=65.0)
    model = MockProvider().build_model("cafe")
    result = MockProvider().verdict([sc], model)
    assert isinstance(result, str)
    assert two_candidates[0].name in result



def test_anthropic_missing_key_raises(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    import pytest
    from pontocerto.providers.anthropic_provider import AnthropicProvider
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicProvider()


def test_anthropic_no_tool_block_raises(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    from pontocerto.providers.anthropic_provider import AnthropicProvider
    class _TextBlock:
        type = "text"; text = "sorry"
    class _Resp: content = [_TextBlock()]
    class _Msgs:
        def create(self, **kw): return _Resp()
    prov = AnthropicProvider()
    prov.client.messages = _Msgs()
    import pytest
    with pytest.raises(ValueError, match="no tool_use block"):
        prov.build_model("cafe")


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


def test_gemini_missing_key_raises(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import pytest
    from pontocerto.providers.gemini_provider import GeminiProvider
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        GeminiProvider()

def test_gemini_parses_function_call(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    from pontocerto.providers.gemini_provider import GeminiProvider
    payload = {
        "business_type": "cafe",
        "target_persona": {"summary": "x", "age_range": [25, 40],
                           "income_bracket": "media_alta", "density_preference": "alta"},
        "catchment_radius_m": 500,
        "weights": {"footfall": 0.3, "demographics": 0.25,
                    "competition": 0.15, "context_fit": 0.3},
        "competition_stance": "demand",
        "category_keywords": ["cafe"],
        "context_categories": ["office"],
        "rationale": "r",
        "zoning_intensity": "media",
    }
    class _FuncCall:
        args = payload
    class _Part:
        function_call = _FuncCall()
    class _Content:
        parts = [_Part()]
    class _Candidate:
        content = _Content()
    class _Resp:
        candidates = [_Candidate()]
    class _FakeClient:
        class models:
            @staticmethod
            def generate_content(*a, **kw): return _Resp()
    prov = GeminiProvider()
    prov._client = _FakeClient()
    m = prov.build_model("cafe")
    assert pytest.approx(m.weights["footfall"]) == 0.3

def test_gemini_no_function_call_raises(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    import pytest
    from pontocerto.providers.gemini_provider import GeminiProvider
    class _Part:
        function_call = None   # no function_call
    class _Content:
        parts = [_Part()]
    class _Candidate:
        content = _Content()
    class _Resp:
        candidates = [_Candidate()]
    class _FakeClient:
        class models:
            @staticmethod
            def generate_content(*a, **kw): return _Resp()
    prov = GeminiProvider()
    prov._client = _FakeClient()
    with pytest.raises(ValueError, match="function_call"):
        prov.build_model("cafe")

def test_factory_routes_to_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    from pontocerto.providers.gemini_provider import GeminiProvider
    assert isinstance(get_provider(), GeminiProvider)
