"""Exercise fail-fast checks for an unavailable Foundation image runtime."""

import json
import sys

from benchmark_execution.preflight_checks import main


def test_missing_foundation_runtime_stops_before_tool_startup(tmp_path, monkeypatch, capsys) -> None:
    """Report the missing image runtime instead of cascading MCP and import errors."""
    foundation = tmp_path / "opt" / "app-foundation"
    foundation.mkdir(parents=True)
    target = tmp_path / "app"
    target.mkdir()
    monkeypatch.chdir(target)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "preflight_checks.py",
            str(foundation),
            json.dumps({"hooks": [], "semble": {"command": "not-started"}}),
        ],
    )

    main()

    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "failed"
    assert record["check"] == "Foundation runtime root"
    assert "pyproject.toml" in record["detail"]
    assert "not-started" not in record["detail"]
