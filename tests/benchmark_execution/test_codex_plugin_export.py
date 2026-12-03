"""Tests for replaying benchmark transcripts through Langfuse's pinned plugin."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from benchmark_execution import codex_plugin_export


def test_export_replays_rollout_with_private_config_and_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Provide private credentials and benchmark context only to the exporter process."""
    bundle = tmp_path / "index.mjs"
    bundle.write_bytes(b"pinned plugin")
    monkeypatch.setattr(codex_plugin_export, "PINNED_BUNDLE_SHA256", hashlib.sha256(b"pinned plugin").hexdigest())
    monkeypatch.setenv(codex_plugin_export.BUNDLE_ENV, str(bundle))
    rollout = tmp_path / "session" / "rollout-1.jsonl"
    rollout.parent.mkdir()
    rollout.write_text("{}\n", encoding="utf-8")
    seen: list[dict[str, object]] = []

    def run(*args: object, **kwargs: object) -> SimpleNamespace:
        """Capture the isolated plugin invocation and its temporary config."""
        environment = kwargs["env"]
        assert isinstance(environment, dict)
        config = json.loads((Path(environment["CODEX_HOME"]) / "langfuse-private.json").read_text())
        seen.append({"args": args, "kwargs": kwargs, "config": config})
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(codex_plugin_export.subprocess, "run", run)
    codex_plugin_export.export_codex_rollouts(
        [rollout], base_url="http://127.0.0.1:3000", public_key="public", secret_key="secret",
        traceparent="00-" + "1" * 32 + "-" + "2" * 16 + "-01",
        metadata={"run_id": "run", "task_id": "task", "configuration_id": "baseline"},
    )

    assert len(seen) == 1
    call = seen[0]
    kwargs = call["kwargs"]
    config = call["config"]
    assert isinstance(kwargs, dict)
    assert isinstance(config, dict)
    assert json.loads(kwargs["input"]) == {"transcript_path": str(rollout)}
    assert kwargs["env"]["LANGFUSE_CODEX_TRACEPARENT"] == "00-" + "1" * 32 + "-" + "2" * 16 + "-01"
    assert config["metadata"] == {"run_id": "run", "task_id": "task", "configuration_id": "baseline"}
    assert config["secret_key"] == "secret"


def test_export_rejects_plugin_warnings_without_echoing_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Surface plugin failure safely instead of silently accepting incomplete traces."""
    bundle = tmp_path / "index.mjs"
    bundle.write_bytes(b"pinned plugin")
    monkeypatch.setattr(codex_plugin_export, "PINNED_BUNDLE_SHA256", hashlib.sha256(b"pinned plugin").hexdigest())
    monkeypatch.setenv(codex_plugin_export.BUNDLE_ENV, str(bundle))
    monkeypatch.setattr(
        codex_plugin_export.subprocess, "run",
        MagicMock(return_value=SimpleNamespace(returncode=0, stdout='{"systemMessage":"[langfuse-private] failed"}', stderr="")),
    )

    with pytest.raises(codex_plugin_export.CodexPluginExportError, match="codex_plugin_export_failed"):
        codex_plugin_export.export_codex_rollouts(
            [tmp_path / "rollout.jsonl"], base_url="http://127.0.0.1:3000", public_key="public",
            secret_key="secret", traceparent="00-" + "1" * 32 + "-" + "2" * 16 + "-01", metadata={},
        )


def test_export_skips_empty_rollout_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not start Node when a saved task contains no Codex sessions."""
    run = MagicMock(side_effect=AssertionError("Node must not run"))
    monkeypatch.setattr(codex_plugin_export.subprocess, "run", run)
    codex_plugin_export.export_codex_rollouts(
        [], base_url="http://127.0.0.1:3000", public_key="public", secret_key="secret",
        traceparent="00-" + "1" * 32 + "-" + "2" * 16 + "-01", metadata={},
    )
    run.assert_not_called()


def test_export_rejects_nonlocal_private_endpoint() -> None:
    """Keep benchmark replay credentials restricted to the local Langfuse service."""
    with pytest.raises(codex_plugin_export.CodexPluginExportError, match="codex_plugin_export_failed"):
        codex_plugin_export.export_codex_rollouts(
            [Path("rollout.jsonl")], base_url="https://example.com", public_key="public",
            secret_key="secret", traceparent="00-" + "1" * 32 + "-" + "2" * 16 + "-01", metadata={},
        )
