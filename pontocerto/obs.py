"""Observability: dual logging (readable console + JSON file).

Usage:
    from pontocerto.obs import configure_logging, get_logger
    configure_logging()                 # once, at app/script startup
    log = get_logger(__name__)          # in each module
    log.info("model.built", extra={"fields": {"business_type": "cafe"}})

All loggers live under the "pontocerto" root logger. The JSON file handler
writes one structured event per line to logs/pontocerto.log (rotating);
the console handler prints human-readable lines.
"""
from __future__ import annotations

import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_ROOT = "pontocerto"
_DEFAULT_LOG_DIR = "logs"
_configured = False


class JsonFormatter(logging.Formatter):
    """One JSON object per record. Structured fields go in record.fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if fields:
            payload["fields"] = fields
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class ConsoleFormatter(logging.Formatter):
    """Human-readable single line, with compact inline fields."""

    def format(self, record: logging.LogRecord) -> str:
        line = (f"{self.formatTime(record, '%H:%M:%S')} "
                f"{record.levelname:<7} {record.name} | {record.getMessage()}")
        fields = getattr(record, "fields", None)
        if fields:
            line += "  " + " ".join(f"{k}={v}" for k, v in fields.items())
        return line


def configure_logging(level: str | None = None,
                      log_dir: str | os.PathLike = _DEFAULT_LOG_DIR,
                      force: bool = False) -> logging.Logger:
    """Configure the 'pontocerto' logger with console + JSON-file handlers.

    Idempotent: repeated calls are no-ops unless force=True.
    Level comes from the `level` arg, else $LOG_LEVEL, else INFO.
    """
    global _configured
    logger = logging.getLogger(LOGGER_ROOT)
    if _configured and not force:
        return logger

    from .config import log_level
    logger.setLevel(level or log_level())
    logger.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(ConsoleFormatter())
    logger.addHandler(console)

    Path(log_dir).mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        Path(log_dir) / "pontocerto.log",
        maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(JsonFormatter())
    logger.addHandler(file_handler)

    # Keep propagation on so pytest's caplog (root handler) can capture events.
    logger.propagate = True
    _configured = True
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a logger nested under the 'pontocerto' root (pass __name__)."""
    return logging.getLogger(name)
