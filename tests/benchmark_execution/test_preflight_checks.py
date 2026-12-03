"""Exercise fail-fast checks for an unavailable Foundation image runtime."""

import json
import sys

from benchmark_execution.preflight_checks import _codegraph_status_text, main


class StatusContent:
    """Minimal MCP content block for CodeGraph status parser tests."""

    def __init__(self, text: str) -> None:
        """Store the text field returned by the MCP SDK."""
        self.text = text


class StatusResponse:
    """Minimal successful CodeGraph MCP response."""

    isError = False

    def __init__(self, text: str) -> None:
        """Wrap one status text content block."""
        self.content = [StatusContent(text)]


def test_codegraph_status_requires_a_nonempty_index() -> None:
    """Accept a populated graph and reject an empty graph before Codex starts."""
    response = StatusResponse("**Files indexed:** 12\n**Total nodes:** 48")

    assert "Files indexed" in _codegraph_status_text(response)


def test_codegraph_status_rejects_missing_index() -> None:
    """Explain how to prepare a task checkout when CodeGraph has no index."""
    response = StatusResponse("**Files indexed:** 0\n**Total nodes:** 0")

    try:
        _codegraph_status_text(response)
    except RuntimeError as error:
        assert "codegraph init" in str(error)
    else:
        raise AssertionError("empty CodeGraph index was accepted")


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
            json.dumps({"hooks": [], "semble": {"command": "not-started"}, "codegraph": None}),
        ],
    )

    main()

    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "failed"
    assert record["check"] == "Foundation runtime root"
    assert "pyproject.toml" in record["detail"]
    assert "not-started" not in record["detail"]
