"""Contract tests for the private Codex marketplace build and its content pins."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from config.langfuse import build_codex_plugin as plugin


def test_pinned_marketplace_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject unpinned inputs and produce the expected patch and installer metadata."""
    upstream = tmp_path / "index.mjs"
    upstream.write_text(
        "\n".join((plugin.MCP_ANCHOR, plugin.HOOK_ANCHOR, plugin.CONFIG_ANCHOR,
                   plugin.EXPORT_FAILURE, plugin.FATAL_FAILURE)),
        encoding="utf-8",
    )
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


@pytest.mark.parametrize(
    ("profile", "override", "warning"),
    [
        (None, None, "missing private profile"),
        ({"enabled": False}, None, None),
        ({"enabled": True}, None, "missing or conflicting loopback configuration"),
        (
            {"enabled": True, "base_url": "http://127.0.0.1:3000", "public_key": "test", "secret_key": "test"},
            "http://192.0.2.1:3000",
            "missing or conflicting loopback configuration",
        ),
    ],
)
def test_private_config_reports_safe_codex_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile: dict[str, str | bool] | None,
    override: str | None,
    warning: str | None,
) -> None:
    """A denied configuration produces a Codex warning and leaves the turn able to finish."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to exercise the Codex hook")
    for name in ("LANGFUSE_CODEX_BASE_URL", "LANGFUSE_BASE_URL", "LANGFUSE_BASEURL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    if override:
        monkeypatch.setenv("LANGFUSE_BASE_URL", override)
    if profile is not None:
        (tmp_path / "langfuse-private.json").write_text(json.dumps(profile))
    script = tmp_path / "routing.mjs"
    script.write_text(
        'import path$1 from "node:path";\n'
        'import {readFile} from "node:fs/promises";\n'
        'async function readConfigFile(file) {\n'
        '  try { return JSON.parse(await readFile(file, "utf8")); } catch { return null; }\n'
        '}\n'
        + plugin.WARNING_HELPER
        + '\nasync function run() {\n'
        + plugin.PRIVATE_CONFIG
        + '\nthrow new Error("denied configuration reached the exporter");\n}\nawait run();\n'
    )
    result = subprocess.run([node, str(script)], capture_output=True, text=True, check=True, timeout=5)
    if warning is None:
        assert result.stdout == ""
    else:
        assert warning in json.loads(result.stdout)["systemMessage"]
