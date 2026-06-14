from pontocerto import config


def test_llm_provider_default(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert config.llm_provider() == "mock"


def test_llm_provider_lowercased(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "Anthropic")
    assert config.llm_provider() == "anthropic"


def test_anthropic_key_none_when_unset(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert config.anthropic_api_key() is None


def test_anthropic_key_read_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert config.anthropic_api_key() == "sk-test"


def test_anthropic_model_default(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    assert config.anthropic_model() == "claude-3-5-sonnet-20241022"


def test_log_level_default(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    assert config.log_level() == "INFO"


def test_log_level_custom(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    assert config.log_level() == "DEBUG"


def test_anthropic_model_custom(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-3-opus-20240229")
    assert config.anthropic_model() == "claude-3-opus-20240229"


def test_anthropic_key_empty_string_returns_none(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert config.anthropic_api_key() is None


def test_llm_provider_uppercase_normalised(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "MOCK")
    assert config.llm_provider() == "mock"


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
