# tests/test_comparison.py
import pytest
from pontocerto.engine import score_candidates  # triggers ScoredCandidate.model_rebuild()
from pontocerto.models import (
    Candidate, TargetPersona, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS,
)
from pontocerto.comparison import compare_areas, AreaComparison, SignalComparison, SIGNAL_LABELS


def _make_scored(name: str, footfall: float, demographics: float,
                 competition: float, context_fit: float) -> ScoredCandidate:
    composite = (footfall + demographics + competition + context_fit) / 4
    return ScoredCandidate(
        candidate=Candidate(name=name, lat=-23.56, lon=-46.69),
        signals=SignalScores(footfall=footfall, demographics=demographics,
                             competition=competition, context_fit=context_fit),
        contributions={k: composite * 0.25 for k in WEIGHT_KEYS},
        composite=composite)


def test_compare_areas_returns_area_comparison():
    a = _make_scored("Faria Lima", 80, 62, 75, 85)
    b = _make_scored("Jardins",    65, 71, 68, 70)
    comp = compare_areas(a, b)
    assert isinstance(comp, AreaComparison)
    assert len(comp.signals) == 4


def test_compare_areas_preserves_inputs():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    assert comp.area_a is a
    assert comp.area_b is b


def test_winner_a_when_score_a_clearly_higher():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    footfall_sig = next(s for s in comp.signals if s.key == "footfall")
    assert footfall_sig.winner == "a"


def test_winner_b_when_score_b_clearly_higher():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    demo_sig = next(s for s in comp.signals if s.key == "demographics")
    assert demo_sig.winner == "b"


def test_tie_when_scores_within_threshold():
    # Difference of exactly 0.5 — under the 1.0 threshold
    a = _make_scored("A", 70.5, 60, 70, 80)
    b = _make_scored("B", 70.0, 60, 70, 80)
    comp = compare_areas(a, b)
    footfall_sig = next(s for s in comp.signals if s.key == "footfall")
    assert footfall_sig.winner == "tie"


def test_a_wins_b_wins_sum_leq_4():
    a = _make_scored("A", 80, 62, 75, 85)
    b = _make_scored("B", 65, 71, 68, 70)
    comp = compare_areas(a, b)
    assert comp.a_wins + comp.b_wins <= 4


def test_summary_contains_winner_name_when_clear():
    a = _make_scored("Faria Lima", 80, 80, 80, 80)
    b = _make_scored("Jardins",    60, 60, 60, 60)
    comp = compare_areas(a, b)
    assert "Faria Lima" in comp.summary
    assert comp.a_wins == 4


def test_summary_contains_empate_when_tied():
    # 2 signals each — exact tie
    a = _make_scored("A", 80, 60, 80, 60)
    b = _make_scored("B", 60, 80, 60, 80)
    comp = compare_areas(a, b)
    assert "mpate" in comp.summary.lower()  # "Empate" case-insensitive


def test_signal_labels_cover_all_weight_keys():
    assert set(SIGNAL_LABELS.keys()) == set(WEIGHT_KEYS)


def test_signals_in_weight_keys_order():
    a = _make_scored("A", 80, 60, 70, 90)
    b = _make_scored("B", 60, 80, 50, 70)
    comp = compare_areas(a, b)
    assert [s.key for s in comp.signals] == list(WEIGHT_KEYS)
