"""Build the private Codex marketplace plugin from a content-pinned Langfuse bundle."""

import argparse
import hashlib
import json
from pathlib import Path

UPSTREAM_VERSION = "0.4.3"
UPSTREAM_SHA256 = "919d4bf7a1d1c1d66dd18b21439d0e1722a49a78b0a0b7558a461a3960fb7580"
VERSION = f"{UPSTREAM_VERSION}+appfoundation.2"
BUNDLE_SHA256 = "48ba3ad550660ff3b9bdca075bf5f67f55e7263b573c40bfc38beddea248b57e"
MARKETPLACE = "app-foundation-local"
PLUGIN = "private-tracing"
MCP_ANCHOR = 'else if (et === "item_completed" && p.item?.type === "SubAgentActivity") {'
MCP_COMPLETION = """else if (et === "item_completed" && p.item?.type === "McpToolCall") {
                const item = p.item;
                if (typeof item.id !== "string" || typeof item.server !== "string" ||
                    typeof item.tool !== "string") continue;
                const startTime = p.started_at_ms ?? ts;
                let call = toolCallsById.get(item.id);
                if (!call) {
                    call = { callId: item.id, name: item.tool, startTime };
                    ensureStep(startTime).toolCalls.push(call);
                    toolCallsById.set(item.id, call);
                }
                call.mcp = { server: item.server, tool: item.tool };
                call.args ??= item.arguments;
                call.output ??= item.result;
                call.endTime = p.completed_at_ms ?? ts;
                if (item.status === "failed") call.error = "MCP call failed";
            } """
CONFIG_ANCHOR = "const config = await getConfig();"
HOOK_ANCHOR = "async function runHook() {"
WARNING_HELPER = """function warnPrivateExport(message) {
    console.log(JSON.stringify({ systemMessage: "[langfuse-private] " + message }));
}
"""
EXPORT_FAILURE = 'debugLog("export incomplete; leaving the remaining turns unmarked so they stay retryable");'
FATAL_FAILURE = 'if (failOnError) process.exitCode = 1;'
PRIVATE_CONFIG = """// A user-owned config opts in to export. Repository config cannot enable it.
    const home = process.env.CODEX_HOME?.trim() || path$1.join(getHomeDir(), ".codex");
    const privateConfig = await readConfigFile(path$1.join(home, "langfuse-private.json"));
    if (!privateConfig) {
        warnPrivateExport("export skipped: missing private profile or unreadable configuration");
        return;
    }
    if (!privateConfig.enabled) return;
    const loopback = new Set(["http://127.0.0.1:3000", "http://localhost:3000"]);
    const endpoints = [
        process.env.LANGFUSE_CODEX_BASE_URL,
        process.env.LANGFUSE_BASE_URL,
        process.env.LANGFUSE_BASEURL
    ].filter((value) => value !== undefined);
    if (!loopback.has(privateConfig.base_url) || endpoints.some((value) => !loopback.has(value)) ||
        !privateConfig.public_key || !privateConfig.secret_key) {
        warnPrivateExport("export skipped: missing or conflicting loopback configuration");
        return;
    }
    const config = ConfigSchema.parse({
        ...DEFAULTS,
        ...privateConfig,
        base_url: "http://127.0.0.1:3000",
        fail_on_error: false
    });"""


def patched_bundle(upstream: Path) -> str:
    """Verify upstream bytes and patch each expected seam exactly once."""
    original = upstream.read_bytes()
    if hashlib.sha256(original).hexdigest() != UPSTREAM_SHA256:
        raise ValueError(f"Expected the published Langfuse Codex {UPSTREAM_VERSION} bundle")
    bundle = original.decode()
    for anchor, replacement in (
        (MCP_ANCHOR, MCP_COMPLETION + MCP_ANCHOR),
        (HOOK_ANCHOR, WARNING_HELPER + HOOK_ANCHOR),
        (CONFIG_ANCHOR, PRIVATE_CONFIG),
        (EXPORT_FAILURE, 'warnPrivateExport("export incomplete; check local Langfuse at 127.0.0.1:3000");'),
        (FATAL_FAILURE, 'warnPrivateExport("export failed; check the private profile and local Langfuse");'),
    ):
        if bundle.count(anchor) != 1:
            raise ValueError("The pinned plugin patch no longer applies exactly once")
        bundle = bundle.replace(anchor, replacement, 1)
    return bundle


def write_json(path: Path, document: dict) -> None:
    """Write deterministic Codex marketplace metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def build(upstream: Path, output: Path) -> Path:
    """Write the plugin and marketplace consumed by Codex's normal installer."""
    bundle = patched_bundle(upstream).encode()
    if hashlib.sha256(bundle).hexdigest() != BUNDLE_SHA256:
        raise ValueError(f"Patched bundle does not match the pin for {VERSION}")
    plugin = output / "plugins" / PLUGIN
    entry = plugin / "dist" / "index.mjs"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_bytes(bundle)
    write_json(
        plugin / ".codex-plugin" / "plugin.json",
        {
            "name": PLUGIN,
            "version": VERSION,
            "description": "Langfuse Codex tracing pinned for the local private project.",
            "repository": "https://github.com/langfuse/codex-observability-plugin",
            "license": "MIT",
            "hooks": "./hooks/hooks.json",
        },
    )
    write_json(
        plugin / "hooks" / "hooks.json",
        {
            "hooks": {
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": 'node "${PLUGIN_ROOT}/dist/index.mjs"',
                                "timeout": 30,
                                "statusMessage": "Saving Codex trace to private Langfuse",
                            }
                        ]
                    }
                ]
            }
        },
    )
    write_json(
        output / ".agents" / "plugins" / "marketplace.json",
        {
            "name": MARKETPLACE,
            "interface": {"displayName": "App Foundation Local"},
            "plugins": [
                {
                    "name": PLUGIN,
                    "source": {"source": "local", "path": f"./plugins/{PLUGIN}"},
                    "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                    "category": "Coding",
                }
            ],
        },
    )
    return entry


def main() -> None:
    """Build from an explicit official bundle path and report the resulting hash."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream_bundle", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / ".codex-marketplace")
    args = parser.parse_args()
    entry = build(args.upstream_bundle, args.output)
    print(f"{PLUGIN}@{MARKETPLACE} {VERSION} sha256={hashlib.sha256(entry.read_bytes()).hexdigest()}")
    print(entry)


if __name__ == "__main__":
    main()
