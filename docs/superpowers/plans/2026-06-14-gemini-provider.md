# Gemini Provider Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `GeminiProvider` so `LLM_PROVIDER=gemini` gives users real AI-powered scoring via Google's free-tier `gemini-1.5-flash` model instead of raising `NotImplementedError`.

**Architecture:** Single new file `pontocerto/providers/gemini_provider.py` following the identical pattern as `anthropic_provider.py` — same `_TOOL` schema, same `_SYSTEM` prompt, different SDK (`google-generativeai`). Three small edits to existing files: `config.py` (2 new getters), `factory.py` (replace `NotImplementedError`), `.env.example` (document keys). Tests append to existing `test_providers.py` and `test_config.py`.

**Tech Stack:** Python, `google-generativeai>=0.8`, pytest (mock client, no real API calls).

---

## File structure

```
pontocerto/providers/gemini_provider.py   NEW — GeminiProvider class
pontocerto/config.py                      MODIFY — add gemini_api_key(), gemini_model()
pontocerto/providers/factory.py           MODIFY — replace NotImplementedError with GeminiProvider
pyproject.toml                            MODIFY — add google-generativeai>=0.8
.env.example                              MODIFY — document GEMINI_API_KEY, GEMINI_MODEL
tests/test_providers.py                   MODIFY — append 4 new tests
tests/test_config.py                      MODIFY — append 2 new tests
```

**Canonical signatures (identical across all tasks):**
- `GeminiProvider.__init__(self)` — reads `gemini_api_key()`, raises `RuntimeError` if absent
- `GeminiProvider.build_model(self, description: str) -> ScoringModel`
- `GeminiProvider.verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str`
- `gemini_api_key() -> str | None`
- `gemini_model() -> str`  (default `"gemini-1.5-flash"`)

---

## Task 1: config getters + dependency + env.example (TDD)

**Files:**
- Modify: `pontocerto/config.py`
- Modify: `pyproject.toml`
- Modify: `.env.example`
- Test: append to `tests/test_config.py`

- [ ] **Step 1: Write failing tests — append to `tests/test_config.py`**

```python
# append to tests/test_config.py
def test_gemini_api_key_none_when_unset(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert config.gemini_api_key() is None

def test_gemini_api_key_read_from_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    assert config.gemini_api_key() == "AIza-test"

def test_gemini_model_default(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert config.gemini_model() == "gemini-1.5-flash"

def test_gemini_model_custom(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-1.5-pro")
    assert config.gemini_model() == "gemini-1.5-pro"
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro
. .venv/bin/activate
pytest tests/test_config.py -v -k "gemini" 2>&1 | head -15
```
Expected: FAIL `AttributeError: module 'pontocerto.config' has no attribute 'gemini_api_key'`

- [ ] **Step 3: Add getters to `pontocerto/config.py`**

After the `log_level()` function, append:

```python
_DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"


def gemini_api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or None


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", _DEFAULT_GEMINI_MODEL)
```

- [ ] **Step 4: Add dependency to `pyproject.toml`**

Read `pyproject.toml` first. In the `dependencies` list, after `"anthropic>=0.34",` add:

```
    "google-generativeai>=0.8",
```

- [ ] **Step 5: Update `.env.example`**

Append after the `ANTHROPIC_MODEL` line:

```
GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash
```

- [ ] **Step 6: Install the new dependency**

```bash
uv sync
python -c "import google.generativeai; print('genai ok:', google.generativeai.__version__)"
```
Expected: `genai ok: X.Y.Z`

- [ ] **Step 7: Run to confirm pass**

```bash
pytest tests/test_config.py -v -k "gemini"
```
Expected: PASS (4 tests)

Full suite:
```bash
pytest tests/ -q
```
Expected: 150 tests pass (146 + 4 new)

- [ ] **Step 8: Commit**

```bash
git add pontocerto/config.py pyproject.toml .env.example tests/test_config.py
git commit -m "feat: add gemini_api_key/gemini_model config getters + google-generativeai dep"
```

---

## Task 2: `GeminiProvider` + factory update (TDD)

**Files:**
- Create: `pontocerto/providers/gemini_provider.py`
- Modify: `pontocerto/providers/factory.py`
- Test: append to `tests/test_providers.py`

- [ ] **Step 1: Write failing tests — append to `tests/test_providers.py`**

```python
# append to tests/test_providers.py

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
    class _FakeModel:
        def generate_content(self, *a, **kw): return _Resp()
    prov = GeminiProvider()
    prov._model_client = _FakeModel()
    m = prov.build_model("cafe")
    assert pytest.approx(m.weights["footfall"]) == 0.3

def test_gemini_no_function_call_raises(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    import pytest
    from pontocerto.providers.gemini_provider import GeminiProvider
    class _Part:
        pass  # no function_call attribute
    class _Content:
        parts = [_Part()]
    class _Candidate:
        content = _Content()
    class _Resp:
        candidates = [_Candidate()]
    class _FakeModel:
        def generate_content(self, *a, **kw): return _Resp()
    prov = GeminiProvider()
    prov._model_client = _FakeModel()
    with pytest.raises(ValueError, match="function_call"):
        prov.build_model("cafe")

def test_factory_routes_to_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    from pontocerto.providers.gemini_provider import GeminiProvider
    assert isinstance(get_provider(), GeminiProvider)
```

- [ ] **Step 2: Run to confirm fails**

```bash
. .venv/bin/activate
pytest tests/test_providers.py -v -k "gemini" 2>&1 | head -20
```
Expected: FAIL `ModuleNotFoundError: pontocerto.providers.gemini_provider` (or `NotImplementedError` for the factory test)

- [ ] **Step 3: Create `pontocerto/providers/gemini_provider.py`**

```python
"""Gemini provider for PontoCerto location scoring.

Uses google-generativeai SDK with forced function calling so the
output is always the structured ScoringModel JSON schema.
"""
from ..models import ScoringModel, ScoredCandidate

# Reuse the identical tool schema and system prompt from AnthropicProvider.
# Gemini uses a different declaration format but the same field definitions.
_FUNCTION_NAME = "emit_scoring_model"

_PARAMETERS = {
    "type": "object",
    "properties": {
        "business_type": {"type": "string"},
        "target_persona": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "age_range": {"type": "array", "items": {"type": "integer"}},
                "income_bracket": {"type": "string",
                                   "enum": ["baixa", "media", "media_alta", "alta"]},
                "density_preference": {"type": "string",
                                       "enum": ["baixa", "media", "alta"]},
            },
            "required": ["summary", "age_range", "income_bracket", "density_preference"],
        },
        "catchment_radius_m": {"type": "integer"},
        "weights": {
            "type": "object",
            "properties": {k: {"type": "number"}
                           for k in ("footfall", "demographics", "competition", "context_fit")},
            "required": ["footfall", "demographics", "competition", "context_fit"],
        },
        "competition_stance": {"type": "string", "enum": ["threat", "demand"]},
        "category_keywords": {"type": "array", "items": {"type": "string"}},
        "context_categories": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
        "zoning_intensity": {"type": "string", "enum": ["baixa", "media", "alta"]},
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
    """Google Gemini provider. Set GEMINI_API_KEY and optionally GEMINI_MODEL in .env."""

    def __init__(self):
        import google.generativeai as genai
        from ..config import gemini_api_key, gemini_model
        key = gemini_api_key()
        if not key:
            raise RuntimeError(
                "GEMINI_API_KEY não definido. Defina no arquivo .env "
                "(veja .env.example) ou exporte a variável de ambiente.")
        genai.configure(api_key=key)
        tools = [genai.protos.Tool(
            function_declarations=[genai.protos.FunctionDeclaration(
                name=_FUNCTION_NAME,
                description="Return the location scoring model for the described business.",
                parameters=genai.protos.Schema(
                    type=genai.protos.Type.OBJECT,
                    properties={
                        k: _schema_to_proto(v, genai)
                        for k, v in _PARAMETERS["properties"].items()
                    },
                    required=_PARAMETERS["required"],
                ),
            )]
        )]
        self._model_client = genai.GenerativeModel(
            model_name=gemini_model(),
            system_instruction=_SYSTEM,
            tools=tools,
        )

    def build_model(self, description: str) -> ScoringModel:
        resp = self._model_client.generate_content(
            description,
            tool_config={
                "function_calling_config": {
                    "mode": "ANY",
                    "allowed_function_names": [_FUNCTION_NAME],
                }
            },
        )
        for part in resp.candidates[0].content.parts:
            if hasattr(part, "function_call"):
                args = dict(part.function_call.args)
                # target_persona arrives as a MapComposite — convert recursively
                if "target_persona" in args:
                    args["target_persona"] = dict(args["target_persona"])
                    if "age_range" in args["target_persona"]:
                        args["target_persona"]["age_range"] = list(
                            args["target_persona"]["age_range"])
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
        resp = self._model_client.generate_content(
            f"Negócio: {model.business_type}. Ranking:\n"
            + "\n".join(lines)
            + "\nEscreva 2 frases explicando por que o 1º vence."
        )
        return resp.text.strip()


# ── helpers ───────────────────────────────────────────────────────────────────

def _schema_to_proto(schema: dict, genai):
    """Recursively convert a JSON-schema dict to a genai Schema proto."""
    t = schema.get("type", "string")
    type_map = {
        "string": genai.protos.Type.STRING,
        "integer": genai.protos.Type.INTEGER,
        "number": genai.protos.Type.NUMBER,
        "boolean": genai.protos.Type.BOOLEAN,
        "array": genai.protos.Type.ARRAY,
        "object": genai.protos.Type.OBJECT,
    }
    proto_type = type_map.get(t, genai.protos.Type.STRING)

    kwargs = {"type": proto_type}

    if t == "object" and "properties" in schema:
        kwargs["properties"] = {
            k: _schema_to_proto(v, genai) for k, v in schema["properties"].items()
        }
        if "required" in schema:
            kwargs["required"] = schema["required"]

    if t == "array" and "items" in schema:
        kwargs["items"] = _schema_to_proto(schema["items"], genai)

    if "enum" in schema:
        kwargs["enum"] = schema["enum"]

    return genai.protos.Schema(**kwargs)
```

- [ ] **Step 4: Update `pontocerto/providers/factory.py`**

Replace the `if name == "gemini":` block (currently raises `NotImplementedError`) with:

```python
    if name == "gemini":
        from .gemini_provider import GeminiProvider
        return GeminiProvider()
```

- [ ] **Step 5: Run to confirm pass**

```bash
. .venv/bin/activate
pytest tests/test_providers.py -v -k "gemini"
```
Expected: PASS (4 tests)

Full suite:
```bash
pytest tests/ -q
```
Expected: 154 tests pass (150 + 4 new)

- [ ] **Step 6: End-to-end smoke test with real API (optional — skip if no key set)**

Only run this if `GEMINI_API_KEY` is set in the environment or `.env`:

```bash
. .venv/bin/activate
python -c "
import os
if not os.environ.get('GEMINI_API_KEY'):
    print('GEMINI_API_KEY not set — skipping live test')
else:
    from pontocerto.providers.gemini_provider import GeminiProvider
    prov = GeminiProvider()
    m = prov.build_model('cafeteria artesanal onde profissionais trabalham')
    print('business_type:', m.business_type)
    print('weights:', {k: round(v,2) for k,v in m.weights.items()})
    print('stance:', m.competition_stance)
    print('LIVE OK')
" 2>&1 | grep -v "Warning\|warn\|Future"
```

- [ ] **Step 7: Commit**

```bash
git add pontocerto/providers/gemini_provider.py pontocerto/providers/factory.py \
        tests/test_providers.py
git commit -m "feat: implement GeminiProvider — free-tier Gemini scoring via google-generativeai"
```

---

## Self-review (completed during planning)

**Spec coverage:**
- §4 `GeminiProvider.__init__` with key check → Task 2 step 3 ✅
- §4 `build_model` with function_call parsing + MapComposite conversion → Task 2 step 3 ✅
- §4 `verdict` with empty guard → Task 2 step 3 ✅
- §5 `gemini_api_key()` / `gemini_model()` getters → Task 1 step 3 ✅
- §6 factory routes to `GeminiProvider` → Task 2 step 4 ✅
- §7 `pyproject.toml` + `.env.example` → Task 1 steps 4–5 ✅
- §8 all 6 tests → Tasks 1 & 2 ✅

**Placeholder scan:** No TBD/TODO. All code blocks are complete. `_schema_to_proto` handles all JSON-schema types used in `_PARAMETERS`. ✅

**Type consistency:** `GeminiProvider` constructor stores the model as `self._model_client` (the `GenerativeModel` object), which is what the tests inject into. `build_model` and `verdict` both call `self._model_client.generate_content(...)`. ✅

**Known risk:** `genai.protos.Schema` with `enum` for nested string types (like `income_bracket`) may need the enum values passed as a list of strings. The `_schema_to_proto` helper passes `kwargs["enum"] = schema["enum"]` which is already a list — correct. ✅
