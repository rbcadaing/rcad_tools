from typing import Any

import pytest

from rcad_tools import cli


def test_cli_runs_uvicorn_with_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))

    cli.main(["--host", "0.0.0.0", "--port", "9001"])

    app, kwargs = calls[0]
    assert app == "rcad_tools.main:create_app"
    assert kwargs["factory"] is True
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 9001
    assert kwargs["access_log"] is False
