"""Central configuration: load .env once, expose typed getters.

`load_dotenv()` runs on import so every module that reads config gets values
from `.env` — not only when `app.py` remembers to call it. Real environment
variables take precedence over `.env` (load_dotenv does not override them).
Getters read `os.environ` at call time, so tests can monkeypatch freely.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()  # no-op when no .env exists; never overrides already-set env vars

_DEFAULT_ANTHROPIC_MODEL = "claude-3-5-sonnet-20241022"


def llm_provider() -> str:
    return os.environ.get("LLM_PROVIDER", "mock").lower()


def anthropic_api_key() -> str | None:
    return os.environ.get("ANTHROPIC_API_KEY") or None


def anthropic_model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", _DEFAULT_ANTHROPIC_MODEL)


def log_level() -> str:
    return os.environ.get("LOG_LEVEL", "INFO")


_DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"


def gemini_api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or None


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", _DEFAULT_GEMINI_MODEL)
