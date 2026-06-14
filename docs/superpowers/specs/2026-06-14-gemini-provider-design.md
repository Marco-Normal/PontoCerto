# Gemini Provider — Design Spec

**Date:** 2026-06-14
**Status:** approved for implementation planning

---

## 1. Problem

`LLM_PROVIDER=gemini` currently raises `NotImplementedError`. Users without an Anthropic key
are limited to the keyword-matching MockProvider. The Gemini free tier (1,500 req/day,
`gemini-1.5-flash`) gives everyone access to real AI-powered scoring at no cost.

## 2. Solution

One new file (`gemini_provider.py`) following the identical pattern as `anthropic_provider.py`.
Three small edits to existing files. Zero architecture changes — the `LLMProvider` Protocol,
`build_model_safe` fallback, and `get_provider()` factory all stay untouched.

## 3. Files changed

| File | Change |
|---|---|
| `pontocerto/providers/gemini_provider.py` | **NEW** — `GeminiProvider` class |
| `pontocerto/providers/factory.py` | Replace `NotImplementedError` with lazy `GeminiProvider` import |
| `pontocerto/config.py` | Add `gemini_api_key()` and `gemini_model()` getters |
| `pyproject.toml` | Add `google-generativeai>=0.8` dependency |
| `.env.example` | Document `GEMINI_API_KEY` and `GEMINI_MODEL` |

## 4. `GeminiProvider`

### SDK

`google-generativeai` (stable; installs as `import google.generativeai as genai`).

### `__init__`

```python
def __init__(self):
    import google.generativeai as genai
    key = gemini_api_key()
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY não definido. Defina no arquivo .env "
            "(veja .env.example) ou exporte a variável de ambiente.")
    genai.configure(api_key=key)
    self.model_name = gemini_model()
    self._genai = genai
```

### `build_model`

Calls `genai.GenerativeModel(self.model_name).generate_content(...)` with:
- System instruction (same Portuguese prompt as Anthropic, asking for the scoring model)
- `tools` list containing one `FunctionDeclaration` named `emit_scoring_model` with
  the same JSON schema as the Anthropic `_TOOL` (reused as a Python dict)
- `tool_config={'function_calling_config': {'mode': 'ANY', 'allowed_function_names': ['emit_scoring_model']}}`
  to force a function call (never plain text)

Parses the response: iterates `response.candidates[0].content.parts`, finds the part
where `hasattr(part, 'function_call')`, reads `part.function_call.args` (a dict-like
object), constructs and returns `ScoringModel(**dict(args))`.

Raises `ValueError("Gemini returned no function_call")` if no function_call part found.

### `verdict`

Same pattern as `AnthropicProvider.verdict`: sends a short prompt with the ranked list,
returns the text response. Returns `"Sem candidatos para avaliar."` for empty `ranked`.

## 5. Config additions

```python
def gemini_api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or None

def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
```

## 6. Factory update

```python
if name == "gemini":
    from .gemini_provider import GeminiProvider
    return GeminiProvider()
```

## 7. `.env.example` additions

```
GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash
```

## 8. Testing

All tests mock the Gemini client — no real API calls.

- `test_gemini_parses_function_call`: inject fake client returning a mock part with
  `.function_call.args` containing a valid `ScoringModel` payload; assert the model parses.
- `test_gemini_missing_key_raises`: `GEMINI_API_KEY` unset → `RuntimeError`.
- `test_gemini_no_function_call_raises`: response with no function_call part → `ValueError`.
- `test_factory_routes_to_gemini`: `LLM_PROVIDER=gemini` + key set → `isinstance(get_provider(), GeminiProvider)`.
- `test_gemini_api_key_config`: config getters follow the same pattern as Anthropic.
- `test_gemini_model_default`: `GEMINI_MODEL` unset → `"gemini-1.5-flash"`.

(Append to `tests/test_providers.py` and `tests/test_config.py`.)

## 9. Non-goals

- No Gemini-specific prompt tuning (reuse the Anthropic system prompt translated to Portuguese).
- No streaming responses.
- No image/vision support (Gemini supports it, but our intake is text-only in the current mock path).
- No Gemini `google-genai` v2 SDK (preview; `google-generativeai` is stable and sufficient).
