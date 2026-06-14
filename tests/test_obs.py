import json
import logging

from pontocerto.obs import JsonFormatter, ConsoleFormatter, configure_logging, get_logger


def test_json_formatter_emits_valid_json():
    rec = logging.LogRecord("pontocerto.test", logging.INFO, __file__, 1,
                            "model.built", None, None)
    rec.fields = {"business_type": "cafe", "weights": {"footfall": 0.3}}
    data = json.loads(JsonFormatter().format(rec))
    assert data["event"] == "model.built"
    assert data["level"] == "INFO"
    assert data["fields"]["business_type"] == "cafe"


def test_configure_logging_idempotent(tmp_path):
    l1 = configure_logging(log_dir=tmp_path, force=True)
    n = len(l1.handlers)
    l2 = configure_logging(log_dir=tmp_path)  # not forced -> no new handlers
    assert len(l2.handlers) == n == 2


def test_file_handler_writes_json_line(tmp_path):
    logger = configure_logging(log_dir=tmp_path, force=True, level="INFO")
    get_logger("pontocerto.test").info("ev.test", extra={"fields": {"a": 1}})
    for h in logger.handlers:
        h.flush()
    last = (tmp_path / "pontocerto.log").read_text(encoding="utf-8").strip().splitlines()[-1]
    data = json.loads(last)
    assert data["event"] == "ev.test" and data["fields"]["a"] == 1


def test_json_formatter_without_fields():
    rec = logging.LogRecord("pontocerto.test", logging.INFO, __file__, 1,
                            "plain.event", None, None)
    data = json.loads(JsonFormatter().format(rec))
    assert data["event"] == "plain.event"
    assert "fields" not in data


def test_json_formatter_with_exc_info():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        rec = logging.LogRecord("pontocerto.test", logging.ERROR, __file__, 1,
                                "error.event", None, sys.exc_info())
        data = json.loads(JsonFormatter().format(rec))
        assert "exc" in data
        assert "ValueError" in data["exc"]


def test_console_formatter_basic():
    rec = logging.LogRecord("pontocerto.test", logging.INFO, __file__, 1,
                            "some.event", None, None)
    line = ConsoleFormatter().format(rec)
    assert "pontocerto.test" in line
    assert "some.event" in line
    assert "INFO" in line


def test_console_formatter_with_fields():
    rec = logging.LogRecord("pontocerto.test", logging.INFO, __file__, 1,
                            "some.event", None, None)
    rec.fields = {"key": "value", "n": 42}
    line = ConsoleFormatter().format(rec)
    assert "key=value" in line
    assert "n=42" in line


def test_console_formatter_without_fields():
    rec = logging.LogRecord("pontocerto.test", logging.DEBUG, __file__, 1,
                            "no.fields", None, None)
    line = ConsoleFormatter().format(rec)
    assert "no.fields" in line
    # No trailing double-space or key=value parts
    assert "=" not in line


def test_configure_logging_propagate_true(tmp_path):
    logger = configure_logging(log_dir=tmp_path, force=True)
    assert logger.propagate is True


def test_analyze_emits_log_events(dataset, two_candidates, caplog):
    # Ensure only caplog's root handler captures (no stale file handler from
    # an earlier test).
    logging.getLogger("pontocerto").handlers.clear()
    from pontocerto.pipeline import analyze
    from pontocerto.providers.mock import MockProvider
    with caplog.at_level(logging.INFO, logger="pontocerto"):
        analyze("cafeteria para trabalhar", two_candidates, dataset, provider=MockProvider())
    events = {r.getMessage() for r in caplog.records}
    assert {"analyze.start", "model.built", "analyze.result"} <= events
