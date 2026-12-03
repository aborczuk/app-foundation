"""Replay retained Codex transcripts through the pinned Langfuse plugin."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Mapping, Sequence

PINNED_BUNDLE_SHA256 = "48ba3ad550660ff3b9bdca075bf5f67f55e7263b573c40bfc38beddea248b57e"
BUNDLE_ENV = "LANGFUSE_CODEX_BUNDLE"
DEFAULT_BUNDLE = Path("config/langfuse/.codex-marketplace/plugins/private-tracing/dist/index.mjs")
_PRIVATE_WARNING = "[langfuse-private]"


class CodexPluginExportError(RuntimeError):
    """Report a safe failure code for a Codex transcript export."""


def export_codex_rollouts(
    rollouts: Sequence[Path],
    *,
    base_url: str,
    public_key: str,
    secret_key: str,
    traceparent: str,
    metadata: Mapping[str, str],
) -> None:
    """Use the pinned plugin to export full Codex traces under a benchmark span."""
    if not rollouts:
        return
    if base_url.rstrip("/") not in {"http://127.0.0.1:3000", "http://localhost:3000"}:
        raise CodexPluginExportError("codex_plugin_export_failed")
    bundle = Path(os.environ.get(BUNDLE_ENV, str(DEFAULT_BUNDLE)))
    try:
        source = bundle.read_bytes()
    except OSError:
        raise CodexPluginExportError("codex_plugin_bundle_missing") from None
    if hashlib.sha256(source).hexdigest() != PINNED_BUNDLE_SHA256:
        raise CodexPluginExportError("codex_plugin_bundle_mismatch")

    with TemporaryDirectory(prefix="benchmark-codex-home-") as home:
        config = {
            "enabled": True,
            "base_url": base_url.rstrip("/"),
            "public_key": public_key,
            "secret_key": secret_key,
            "metadata": dict(metadata),
        }
        (Path(home) / "langfuse-private.json").write_text(
            json.dumps(config, separators=(",", ":")), encoding="utf-8"
        )
        environment = os.environ.copy()
        environment.update({
            "CODEX_HOME": home,
            "LANGFUSE_BASE_URL": base_url.rstrip("/"),
            "LANGFUSE_CODEX_BASE_URL": base_url.rstrip("/"),
            "LANGFUSE_CODEX_TRACEPARENT": traceparent,
            "LANGFUSE_CODEX_DEBUG": "false",
        })
        for rollout in rollouts:
            try:
                process = subprocess.run(
                    ["node", str(bundle)],
                    input=json.dumps({"transcript_path": str(rollout)}),
                    capture_output=True,
                    check=False,
                    env=environment,
                    text=True,
                    timeout=30,
                )
            except (OSError, subprocess.SubprocessError):
                raise CodexPluginExportError("codex_plugin_execution_failed") from None
            if process.returncode != 0 or _PRIVATE_WARNING in process.stdout:
                raise CodexPluginExportError("codex_plugin_export_failed")
