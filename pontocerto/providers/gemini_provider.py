"""Gemini provider for PontoCerto location scoring.

Uses google-genai v2 SDK (google.genai) with forced function calling.
"""
from ..models import ScoringModel, ScoredCandidate

_FUNCTION_NAME = "emit_scoring_model"

# JSON-schema for the scoring model — identical to the Anthropic tool schema.
_PARAMETERS = {
    "type": "OBJECT",
    "properties": {
        "business_type":     {"type": "STRING"},
        "target_persona": {
            "type": "OBJECT",
            "properties": {
                "summary":            {"type": "STRING"},
                "age_range":          {"type": "ARRAY",
                                       "items": {"type": "INTEGER"}},
                "income_bracket":     {"type": "STRING",
                                       "enum": ["baixa", "media", "media_alta", "alta"]},
                "density_preference": {"type": "STRING",
                                       "enum": ["baixa", "media", "alta"]},
            },
            "required": ["summary", "age_range", "income_bracket", "density_preference"],
        },
        "catchment_radius_m": {"type": "INTEGER"},
        "weights": {
            "type": "OBJECT",
            "properties": {k: {"type": "NUMBER"}
                           for k in ("footfall", "demographics", "competition", "context_fit")},
            "required": ["footfall", "demographics", "competition", "context_fit"],
        },
        "competition_stance":  {"type": "STRING", "enum": ["threat", "demand"]},
        "category_keywords":   {"type": "ARRAY", "items": {"type": "STRING"}},
        "context_categories":  {"type": "ARRAY", "items": {"type": "STRING"}},
        "rationale":           {"type": "STRING"},
        "zoning_intensity":    {"type": "STRING", "enum": ["baixa", "media", "alta"]},
    },
    "required": [
        "business_type", "target_persona", "catchment_radius_m", "weights",
        "competition_stance", "category_keywords", "context_categories",
        "zoning_intensity",
    ],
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
    "negócio. "
    "Classifique a intensidade de uso do negócio (zoning_intensity): baixa (escritório quieto, "
    "farmácia, papelaria), media (café, restaurante, academia, loja), alta (bar, boate, "
    "industria ruidosa, shows)."
)


class GeminiProvider:
    """Google Gemini provider. Set GEMINI_API_KEY (and optionally GEMINI_MODEL) in .env."""

    def __init__(self):
        from google import genai
        from google.genai import types
        from ..config import gemini_api_key, gemini_model
        key = gemini_api_key()
        if not key:
            raise RuntimeError(
                "GEMINI_API_KEY não definido. Defina no arquivo .env "
                "(veja .env.example) ou exporte a variável de ambiente.")
        self._client = genai.Client(api_key=key)
        self._model_name = gemini_model()
        self._types = types

    def build_model(self, description: str) -> ScoringModel:
        types = self._types
        tool = types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name=_FUNCTION_NAME,
                description="Return the location scoring model for the described business.",
                parameters=_PARAMETERS,
            )
        ])
        cfg = types.GenerateContentConfig(
            system_instruction=_SYSTEM,
            tools=[tool],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="ANY",
                    allowed_function_names=[_FUNCTION_NAME],
                )
            ),
        )
        resp = self._client.models.generate_content(
            model=self._model_name,
            contents=description,
            config=cfg,
        )
        for part in resp.candidates[0].content.parts:
            if part.function_call:
                args = dict(part.function_call.args)
                # Nested MapComposite objects need explicit conversion
                if "target_persona" in args:
                    tp = dict(args["target_persona"])
                    if "age_range" in tp:
                        tp["age_range"] = list(tp["age_range"])
                    args["target_persona"] = tp
                if "weights" in args:
                    args["weights"] = dict(args["weights"])
                if "category_keywords" in args:
                    args["category_keywords"] = list(args["category_keywords"])
                if "context_categories" in args:
                    args["context_categories"] = list(args["context_categories"])
                return ScoringModel(**args)
        raise ValueError("Gemini returned no function_call")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        lines = [f"{i+1}. {s.candidate.name}: {s.composite:.0f}/100"
                 for i, s in enumerate(ranked)]
        resp = self._client.models.generate_content(
            model=self._model_name,
            contents=(
                f"Negócio: {model.business_type}. Ranking:\n"
                + "\n".join(lines)
                + "\nEscreva 2 frases explicando por que o 1º vence."
            ),
        )
        return resp.text.strip()
