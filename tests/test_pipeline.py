from pontocerto.providers.mock import MockProvider
from pontocerto.pipeline import analyze

def test_analyze_ranks_and_explains(dataset, two_candidates):
    model, ranked, verdict = analyze("cafeteria para trabalhar", two_candidates, dataset,
                                     provider=MockProvider())
    assert len(ranked) == 2
    assert ranked[0].composite >= ranked[1].composite
    assert ranked[0].candidate.name in verdict
    assert model.business_type == "cafeteria"

def test_radius_override_changes_model(dataset, two_candidates):
    model, _, _ = analyze("cafe", two_candidates, dataset, provider=MockProvider(),
                          radius_override=900)
    assert model.catchment_radius_m == 900

def test_verdict_failure_falls_back_to_template(dataset, two_candidates):
    class _BadVerdict(MockProvider):
        def verdict(self, ranked, model): raise RuntimeError("down")
    _, ranked, verdict = analyze("cafe", two_candidates, dataset, provider=_BadVerdict())
    assert isinstance(verdict, str) and ranked[0].candidate.name in verdict
