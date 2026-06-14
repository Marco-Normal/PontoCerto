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
                target_persona=_persona("Jovens profissionais 25–40, renda média-alta",
                                        "media_alta", "alta"),
                catchment_radius_m=500,
                weights={"footfall": 0.30, "demographics": 0.25, "competition": 0.15, "context_fit": 0.30},
                category_keywords=["cafe", "coffee_shop", "cafeteria"],
                context_categories=["office", "coworking", "bank", "university"],
                zoning_intensity="media",
                rationale="Café depende de fluxo e renda; aglomeração de cafés sinaliza demanda "
                          "(efeito de polo). Concorrência = demand porque rua de cafés atrai mais público.")

        if any(k in d for k in ("roupa", "boutique", "vestu", "moda", "fashion")):
            return ScoringModel(
                business_type="loja de roupas", competition_stance="demand",
                target_persona=_persona("Consumidores de varejo de moda, renda média", "media", "media"),
                catchment_radius_m=700,
                weights={"footfall": 0.30, "demographics": 0.20, "competition": 0.15, "context_fit": 0.35},
                category_keywords=["clothes", "boutique", "fashion"],
                context_categories=["mall", "department_store", "clothes", "shoes", "jewelry"],
                zoning_intensity="media",
                rationale="Varejo de moda se beneficia de polos comerciais; lojas similares por perto "
                          "atraem quem quer comparar preços (demand).")

        if any(k in d for k in ("restaurante", "comida", "food", "bistrô", "bistro")):
            return ScoringModel(
                business_type="restaurante", competition_stance="demand",
                target_persona=_persona("Público amplo, almoço e jantar, renda média",
                                        "media", "alta"),
                catchment_radius_m=400,
                weights={"footfall": 0.35, "demographics": 0.20, "competition": 0.15, "context_fit": 0.30},
                category_keywords=["restaurant", "fast_food", "cafe"],
                context_categories=["office", "tourism", "attraction", "hotel", "theatre"],
                zoning_intensity="media",
                rationale="Restaurantes prosperam em corredores gastronômicos; fluxo de escritórios e turistas "
                          "são os melhores clientes. Concorrência sinaliza polo de gastronomia (demand).")

        if any(k in d for k in ("academia", "gym", "fitness", "pilates", "crossfit")):
            return ScoringModel(
                business_type="academia / fitness", competition_stance="threat",
                target_persona=_persona("Adultos 20–45 que praticam esporte regularmente",
                                        "media_alta", "alta", age=(20, 45)),
                catchment_radius_m=800,
                weights={"footfall": 0.20, "demographics": 0.30, "competition": 0.25, "context_fit": 0.25},
                category_keywords=["gym", "fitness_centre", "sports_centre"],
                context_categories=["residential", "park", "leisure", "sports_centre"],
                zoning_intensity="media",
                rationale="Academia depende de fidelidade de bairro: raio maior, concorrência é saturação "
                          "(threat). Perfil demográfico e área com lazer/esporte pesam mais.")

        if any(k in d for k in ("farmácia", "farmacia", "drogaria", "saúde", "saude")):
            return ScoringModel(
                business_type="farmácia / drogaria", competition_stance="threat",
                target_persona=_persona("Moradores locais, todas as idades", "media", "alta"),
                catchment_radius_m=400,
                weights={"footfall": 0.30, "demographics": 0.35, "competition": 0.25, "context_fit": 0.10},
                category_keywords=["pharmacy", "chemist"],
                context_categories=["clinic", "hospital", "doctors", "residential"],
                zoning_intensity="baixa",
                rationale="Farmácia serve moradores do entorno imediato; concorrência próxima divide a clientela "
                          "(threat). Alta densidade residencial e infraestrutura de saúde são ideais.")

        if any(k in d for k in ("padaria", "bakery", "pão", "confeitaria")):
            return ScoringModel(
                business_type="padaria / confeitaria", competition_stance="threat",
                target_persona=_persona("Moradores de bairro, manhã e tarde, renda média",
                                        "media", "alta"),
                catchment_radius_m=350,
                weights={"footfall": 0.30, "demographics": 0.30, "competition": 0.25, "context_fit": 0.15},
                category_keywords=["bakery", "confectionery", "pastry"],
                context_categories=["residential", "school", "park"],
                zoning_intensity="baixa",
                rationale="Padaria serve o bairro imediato; outra padaria a 300 m é concorrência direta "
                          "(threat). Raio pequeno e densidade residencial são o que importa.")

        # Generic fallback
        return ScoringModel(
            business_type="negócio genérico", competition_stance="threat",
            target_persona=_persona("Público geral local", "media", "media"),
            catchment_radius_m=500,
            weights={"footfall": 0.35, "demographics": 0.30, "competition": 0.20, "context_fit": 0.15},
            category_keywords=[], context_categories=["marketplace"],
            zoning_intensity="media",
            rationale="Categoria não reconhecida: pesos padrão priorizando fluxo e demografia. "
                      "Use a versão com IA real para um modelo mais preciso.")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        top = ranked[0]
        return (f"{top.candidate.name} lidera ({top.composite:.0f}/100) para "
                f"{model.business_type}: melhor equilíbrio entre fluxo, demografia e contexto.")
