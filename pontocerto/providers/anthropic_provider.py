from ..models import ScoringModel, ScoredCandidate

_TOOL = {
    "name": "emit_scoring_model",
    "description": "Return the location scoring model for the described business.",
    "input_schema": {
        "type": "object",
        "properties": {
            "business_type": {"type": "string"},
            "target_persona": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "age_range": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                    "income_bracket": {"enum": ["baixa", "media", "media_alta", "alta"]},
                    "density_preference": {"enum": ["baixa", "media", "alta"]},
                },
                "required": ["summary", "age_range", "income_bracket", "density_preference"],
            },
            "catchment_radius_m": {"type": "integer"},
            "weights": {
                "type": "object",
                "properties": {k: {"type": "number"} for k in
                               ("footfall", "demographics", "competition", "context_fit")},
                "required": ["footfall", "demographics", "competition", "context_fit"],
            },
            "competition_stance": {"enum": ["threat", "demand"]},
            "category_keywords": {"type": "array", "items": {"type": "string"}},
            "context_categories": {"type": "array", "items": {"type": "string"}},
            "rationale": {"type": "string"},
            "zoning_intensity": {"enum": ["baixa", "media", "alta"]},
        },
        "required": ["business_type", "target_persona", "catchment_radius_m", "weights",
                     "competition_stance", "category_keywords", "context_categories", "zoning_intensity"],
    },
}

_SYSTEM = (
    "Você é um analista de localização comercial no Brasil. Leia a descrição do negócio e "
    "preencha o modelo de pontuação: persona-alvo, raio de captação (150–1500 m), pesos dos "
    "quatro sinais (footfall, demographics, competition, context_fit; somando ~1.0), se a "
    "concorrência próxima é ameaça (threat) ou sinal de demanda (demand), palavras-chave da "
    "mesma categoria (category_keywords) e categorias de POIs que indicam o tipo de área ideal "
    "(context_categories). Use tags do OpenStreetMap quando possível. No campo rationale, "
    "explique em linguagem simples por que estes pesos foram escolhidos e, em especial, por que "
    "a concorrência próxima é tratada como ameaça (threat) ou como demanda (demand) para este "
    "negócio."
    " Classifique a intensidade de uso do negócio (zoning_intensity): baixa (escritório quieto, farmácia, papelaria), media (café, restaurante, academia, loja), alta (bar, boate, industria ruidosa, shows)."
)

class AnthropicProvider:
    def __init__(self):
        from anthropic import Anthropic
        from ..config import anthropic_api_key, anthropic_model
        key = anthropic_api_key()
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY não definido. Defina no arquivo .env "
                "(veja .env.example) ou exporte a variável de ambiente.")
        self.client = Anthropic(api_key=key)
        self.model = anthropic_model()

    def build_model(self, description: str) -> ScoringModel:
        resp = self.client.messages.create(
            model=self.model, max_tokens=1024, system=_SYSTEM,
            tools=[_TOOL], tool_choice={"type": "tool", "name": "emit_scoring_model"},
            messages=[{"role": "user", "content": description}])
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                return ScoringModel(**block.input)
        raise ValueError("Anthropic returned no tool_use block")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        lines = [f"{i+1}. {s.candidate.name}: {s.composite:.0f}/100" for i, s in enumerate(ranked)]
        resp = self.client.messages.create(
            model=self.model, max_tokens=300,
            messages=[{"role": "user", "content":
                       f"Negócio: {model.business_type}. Ranking:\n" + "\n".join(lines) +
                       "\nEscreva 2 frases explicando por que o 1º vence."}])
        return "".join(getattr(b, "text", "") for b in resp.content).strip()
