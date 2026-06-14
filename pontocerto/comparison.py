"""Side-by-side area comparison — pure arithmetic, no AI call."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from .models import WEIGHT_KEYS

if TYPE_CHECKING:
    from .models import ScoredCandidate

TIE_THRESHOLD: float = 1.0

SIGNAL_LABELS: dict[str, str] = {
    "footfall":     "Fluxo",
    "demographics": "Demografia",
    "competition":  "Concorrência",
    "context_fit":  "Contexto",
}


@dataclass
class SignalComparison:
    name: str
    key: str
    score_a: float
    score_b: float
    winner: Literal["a", "b", "tie"]


@dataclass
class AreaComparison:
    area_a: "ScoredCandidate"
    area_b: "ScoredCandidate"
    signals: list[SignalComparison]
    a_wins: int
    b_wins: int
    summary: str


def compare_areas(a: "ScoredCandidate", b: "ScoredCandidate") -> AreaComparison:
    """Compare two scored candidates signal-by-signal.

    Differences < TIE_THRESHOLD (1.0 pt) are treated as ties.
    """
    signals: list[SignalComparison] = []
    a_wins = 0
    b_wins = 0
    a_winning_signals: list[str] = []
    b_winning_signals: list[str] = []

    sa = a.signals.model_dump()
    sb = b.signals.model_dump()

    for key in WEIGHT_KEYS:
        score_a = float(sa[key])
        score_b = float(sb[key])
        diff = score_a - score_b
        if abs(diff) < TIE_THRESHOLD:
            winner: Literal["a", "b", "tie"] = "tie"
        elif diff > 0:
            winner = "a"
            a_wins += 1
            a_winning_signals.append(SIGNAL_LABELS[key])
        else:
            winner = "b"
            b_wins += 1
            b_winning_signals.append(SIGNAL_LABELS[key])
        signals.append(SignalComparison(
            name=SIGNAL_LABELS[key], key=key,
            score_a=score_a, score_b=score_b, winner=winner))

    name_a = a.candidate.name
    name_b = b.candidate.name
    if a_wins > b_wins:
        summary = f"{name_a} vence em {a_wins} de 4 sinais"
        if a_wins >= 2:
            summary += f" — especialmente em {' e '.join(a_winning_signals[:2])}"
    elif b_wins > a_wins:
        summary = f"{name_b} vence em {b_wins} de 4 sinais"
        if b_wins >= 2:
            summary += f" — especialmente em {' e '.join(b_winning_signals[:2])}"
    else:
        summary = f"Empate: cada área vence em {a_wins} sinal" + (
            "" if a_wins == 1 else "is")

    return AreaComparison(
        area_a=a, area_b=b,
        signals=signals,
        a_wins=a_wins, b_wins=b_wins,
        summary=summary)
