from __future__ import annotations

import json
from pathlib import Path


def test_codex_hooks_manifest_registers_pretool_edit_guard() -> None:
    """The repo-local Codex manifest routes supported edits through the pre-tool guard."""
    manifest = json.loads(Path(".codex/hooks.json").read_text())
    hooks = manifest["hooks"]

    assert set(hooks) == {"PreToolUse"}
    pretool_matchers = {entry["matcher"] for entry in hooks["PreToolUse"]}
    assert "Edit|Write|MultiEdit|apply_patch" in pretool_matchers
