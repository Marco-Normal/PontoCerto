from pontocerto.models import ScoringModel
from pontocerto.defaults import default_model_for, build_model_safe

class _Boom:
    def __init__(self): self.calls = 0
    def build_model(self, description):
        self.calls += 1
        raise RuntimeError("LLM down")

class _OnceThenOk:
    def __init__(self): self.calls = 0
    def build_model(self, description):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("flaky")
        from pontocerto.providers.mock import MockProvider
        return MockProvider().build_model(description)

def test_default_model_is_valid():
    assert isinstance(default_model_for("cafe"), ScoringModel)

def test_safe_falls_back_after_retry():
    p = _Boom()
    m = build_model_safe(p, "cafe")
    assert isinstance(m, ScoringModel)
    assert p.calls == 2  # tried twice, then default

def test_safe_recovers_on_retry():
    p = _OnceThenOk()
    m = build_model_safe(p, "cafe")
    assert isinstance(m, ScoringModel)
    assert p.calls == 2
