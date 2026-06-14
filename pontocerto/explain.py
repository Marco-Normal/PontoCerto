"""Plain-language explanations of the scoring model for end users.

Deterministic (no LLM): turns the model's weights + competition stance into
human text so a high *competition* score is never confusing. Every score is
framed as "higher = better for THIS business", with the competition direction
made explicit (more competitors can be good or bad depending on the business).
"""
from __future__ import annotations

from .models import ScoringModel

SCORE_NOTE = (
    "Todas as notas vão de 0 a 100, onde **maior = melhor para este negócio** — "
    "já considerando se a concorrência por perto é boa ou ruim para ele."
)


def competition_hint(model: ScoringModel) -> str:
    """Short directional hint for the competition bar label."""
    return "mais = melhor" if model.competition_stance == "demand" else "menos = melhor"


def explain_signals(model: ScoringModel) -> dict[str, str]:
    """One human-readable sentence per signal, keyed by WEIGHT_KEYS names."""
    if model.competition_stance == "demand":
        competition = (
            "Concorrência — para este negócio, **mais** concorrentes do mesmo tipo por perto "
            "é **bom**: indica demanda comprovada e efeito de polo (ex.: uma rua conhecida "
            "pelos seus bares atrai mais público). Por isso a nota sobe com mais concorrentes."
        )
    else:
        competition = (
            "Concorrência — para este negócio, **menos** concorrentes do mesmo tipo por perto "
            "é **bom**: evita um mercado saturado. Por isso a nota sobe com menos concorrentes."
        )
    return {
        "footfall": (
            "Fluxo — movimento de pessoas estimado pela densidade de comércios, pontos de "
            "transporte e cruzamentos de ruas. Mais movimento = nota maior."
        ),
        "demographics": (
            "Demografia — o quanto o perfil de quem vive na região (renda, idade, densidade) "
            "combina com o seu cliente-alvo."
        ),
        "competition": competition,
        "context_fit": (
            "Contexto — se a região tem o 'tipo certo' de lugar para o negócio "
            "(ex.: escritórios e coworkings ao redor para um café de trabalho)."
        ),
    }
