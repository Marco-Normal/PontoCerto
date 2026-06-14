import json
import logging

from pontocerto.obs import JsonFormatter, configure_logging, get_logger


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
