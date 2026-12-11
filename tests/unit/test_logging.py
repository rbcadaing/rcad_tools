import json
import logging

import pytest
import structlog

from rcad_tools.infrastructure.logging import configure_logging


def test_json_logs_contain_required_fields(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", "json")

    with structlog.contextvars.bound_contextvars(request_id="req-1"):
        structlog.get_logger("test").info("something_happened", answer=42)

    record = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert record["event"] == "something_happened"
    assert record["level"] == "info"
    assert record["request_id"] == "req-1"
    assert record["answer"] == 42
    assert "timestamp" in record


def test_stdlib_logs_are_rendered_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", "json")

    logging.getLogger("third.party").warning("from stdlib")

    record = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert record["event"] == "from stdlib"
    assert record["level"] == "warning"


def test_console_format_is_not_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", "console")

    structlog.get_logger("test").info("human_readable")

    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert "human_readable" in line
    with pytest.raises(json.JSONDecodeError):
        json.loads(line)


def test_reconfiguring_does_not_duplicate_handlers() -> None:
    configure_logging("INFO", "json")
    configure_logging("DEBUG", "json")

    names = [h.get_name() for h in logging.getLogger().handlers]
    assert names.count("rcad_tools") == 1
    assert logging.getLogger().level == logging.DEBUG
