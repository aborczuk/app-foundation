"""Run Foundation checks in Harbor's agent environment before starting Codex."""

import json
import shlex
from pathlib import Path
from typing import Any

from harbor.agents.installed.codex import Codex  # pyright: ignore[reportMissingImports]
from harbor.environments.base import BaseEnvironment  # pyright: ignore[reportMissingImports]

_SEMBLE_ENV = ["SEMBLE_CACHE_LOCATION", "XDG_CACHE_HOME", "HF_HUB_OFFLINE"]


class PreflightCodex(Codex):
    """Keep the pinned Harbor Codex agent and verify its Foundation components."""

    def _build_effective_config(self, openai_base_url: str | None = None) -> dict[str, Any]:
        """Forward the container's Semble cache variables through Codex stdio."""
        config = super()._build_effective_config(openai_base_url)
        semble = config.get("mcp_servers", {}).get("semble")
        if semble and "command" in semble:
            semble["env_vars"] = list(dict.fromkeys([*semble.get("env_vars", []), *_SEMBLE_ENV]))
        return config

    async def configure(self, environment: BaseEnvironment) -> None:
        """Use the same task directory, agent user and commands as regular execution."""
        await super().configure(environment)
        config = self._build_effective_config()
        settings = {
            "hooks": config.get("hooks", {}).get("PreToolUse", []),
            "semble": config.get("mcp_servers", {}).get("semble"),
            "codegraph": config.get("mcp_servers", {}).get("codegraph"),
        }
        foundation_root = self.extra_env["BENCHMARK_FOUNDATION_ROOT"]
        guest = "/tmp/foundation-benchmark-preflight.py"
        await environment.upload_file(Path(__file__).with_name("preflight_checks.py"), guest)
        command = shlex.join([
            "uv", "run", "--project", foundation_root, "--no-sync", "python",
            guest, foundation_root, json.dumps(settings),
        ])
        record = self.logs_dir / "foundation-preflight.jsonl"
        try:
            result = await self.exec_as_agent(environment, command, timeout_sec=90)
        except RuntimeError as error:
            record.write_text(json.dumps({"status": "failed", "check": "preflight process"}) + "\n")
            raise RuntimeError("Foundation benchmark preflight could not start. See Harbor agent setup logs.") from error
        record.write_text(result.stdout or "", encoding="utf-8")
        for line in (result.stdout or "").splitlines():
            outcome = json.loads(line)
            if outcome["status"] == "failed":
                raise RuntimeError(f"Foundation benchmark preflight failed: {outcome['check']}: {outcome['detail']}")
