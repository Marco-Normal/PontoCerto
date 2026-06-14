from ..models import ScoringModel, TargetPersona, ScoredCandidate

def _persona(summary, income, density, age=(25, 40)):
    return TargetPersona(summary=summary, age_range=age,
                         income_bracket=income, density_preference=density)

class MockProvider:
    """Keyword-aware offline ScoringModel. Default provider + on-stage safety net."""

    def build_model(self, description: str) -> ScoringModel:
        d = description.lower()
        if any(k in d for k in ("cafe", "café", "cafeteria", "coffee", "trabalh")):
            return ScoringModel(
                business_type="cafeteria", competition_stance="demand",
                target_persona=_persona("Jovens profissionais 25–40, renda média-alta", "media_alta", "alta"),
                catchment_radius_m=500,
                weights={"footfall": 0.30, "demographics": 0.25, "competition": 0.15, "context_fit": 0.30},
                category_keywords=["cafe", "coffee_shop", "cafeteria"],
                context_categories=["office", "coworking", "bank"],
                rationale="Café depende de fluxo e renda; aglomeração de cafés sinaliza demanda.")
        if any(k in d for k in ("roupa", "loja", "boutique", "vestu", "moda")):
            return ScoringModel(
                business_type="loja de roupas", competition_stance="demand",
                target_persona=_persona("Consumidores de varejo de moda", "media", "media"),
                catchment_radius_m=700,
                weights={"footfall": 0.30, "demographics": 0.20, "competition": 0.15, "context_fit": 0.35},
                category_keywords=["clothes", "boutique", "fashion"],
                context_categories=["mall", "department_store", "clothes", "shoes"],
                rationale="Varejo de moda se beneficia de polos comerciais e fluxo.")
        return ScoringModel(
            business_type="negócio genérico", competition_stance="threat",
            target_persona=_persona("Público geral local", "media", "media"),
            catchment_radius_m=500,
            weights={"footfall": 0.35, "demographics": 0.30, "competition": 0.20, "context_fit": 0.15},
            category_keywords=[], context_categories=["marketplace"],
            rationale="Sem categoria clara: prioriza fluxo e demografia.")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        top = ranked[0]
        return (f"{top.candidate.name} lidera ({top.composite:.0f}/100) para "
                f"{model.business_type}: melhor equilíbrio entre fluxo, demografia e contexto.")
