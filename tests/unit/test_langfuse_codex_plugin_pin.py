"""Contract tests for the private Codex marketplace build and its content pins."""

import hashlib
import json
from pathlib import Path

import pytest

from config.langfuse import build_codex_plugin as plugin


def test_pinned_marketplace_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject unpinned inputs and produce the expected patch and installer metadata."""
    upstream = tmp_path / "index.mjs"
    upstream.write_text(f"{plugin.MCP_ANCHOR}\n{plugin.CONFIG_ANCHOR}", encoding="utf-8")
    with pytest.raises(ValueError, match="published Langfuse Codex"):
        plugin.build(upstream, tmp_path)

    monkeypatch.setattr(plugin, "UPSTREAM_SHA256", hashlib.sha256(upstream.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="does not match the pin"):
        plugin.build(upstream, tmp_path)

    pinned = plugin.patched_bundle(upstream)
    monkeypatch.setattr(plugin, "BUNDLE_SHA256", hashlib.sha256(pinned.encode()).hexdigest())
    entry = plugin.build(upstream, tmp_path)
    assert entry.read_text(encoding="utf-8") == pinned
    assert 'p.item?.type === "McpToolCall"' in pinned
    assert 'base_url: "http://127.0.0.1:3000"' in pinned
    manifest = json.loads((tmp_path / ".agents/plugins/marketplace.json").read_bytes())
    assert (tmp_path / manifest["plugins"][0]["source"]["path"]).resolve() == entry.parent.parent
    hooks = json.loads((entry.parent.parent / "hooks/hooks.json").read_bytes())
    assert hooks["hooks"]["Stop"][0]["hooks"][0]["command"] == 'node "${PLUGIN_ROOT}/dist/index.mjs"'
