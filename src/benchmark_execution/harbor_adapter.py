"""Map the benchmark catalog to the pinned Harbor CLI's job configuration."""

import json
import os
import shlex
import tomllib
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import TypeAdapter

from benchmark_execution.config import ProfileCatalog
from benchmark_execution.models import PathIdentifier

HARBOR_VERSION = "0.27.0"
CODEX_VERSION = "0.171.0"
_PATH_IDENTIFIER = TypeAdapter(PathIdentifier)
_CODEX_SETTINGS = ("model_auto_compact_token_limit", "tool_output_token_limit", "compact_prompt")
PREFLIGHT_AGENT = "benchmark_execution.harbor_preflight:PreflightCodex"


def _resolve_tasks(task_paths: Sequence[Path]) -> list[dict[str, str]]:
    """Resolve the original Harbor task directories without rewriting their definitions."""
    if not task_paths:
        raise ValueError("Select at least one Harbor task directory")
    task_ids: set[str] = set()
    tasks = []
    for path in task_paths:
        task = path.resolve()
        if not (task / "task.toml").is_file():
            raise ValueError(f"Harbor task directory must contain task.toml: {task}")
        task_id = _PATH_IDENTIFIER.validate_python(task.name)
        if task_id in task_ids:
            raise ValueError(f"Duplicate Harbor task ID: {task_id}")
        task_ids.add(task_id)
        tasks.append({"path": str(task)})
    return tasks


def _load_hooks(path: Path, runtime_root: PurePosixPath) -> dict[str, Any]:
    """Rebase trusted Python hook scripts from a project configuration onto the image runtime."""
    hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
    source_root = path.parent if path.parent.name != ".codex" else path.parent.parent
    for groups in hooks.values():
        for group in groups:
            for hook in group["hooks"]:
                command = shlex.split(hook.get("command", ""))
                if hook.get("type") != "command" or len(command) < 2 or command[0] not in {"python", "python3"}:
                    raise ValueError(f"Benchmark hooks must invoke a Python script in {path}")
                script = PurePosixPath(command[1])
                if script.suffix != ".py" or ".." in script.parts:
                    raise ValueError(f"Invalid benchmark hook script {script} in {path}")
                candidates = (PurePosixPath(*script.parts[i:]) for i in range(1, len(script.parts))) if script.is_absolute() else (script,)
                relative = next((candidate for candidate in candidates if (source_root / candidate).is_file()), None)
                if relative is None:
                    raise ValueError(f"Benchmark hook script {script.name} not found under {source_root}")
                hook["command"] = shlex.join(["uv", "run", "--project", str(runtime_root), "--no-sync", "python", str(runtime_root / relative), *command[2:]])
    return hooks


def _codex_auth_env() -> dict[str, str]:
    """Pass an existing host Codex login path to Harbor without copying its contents into config."""
    configured_path = os.environ.get("CODEX_AUTH_JSON_PATH")
    if configured_path:
        auth_file = Path(configured_path).expanduser()
    else:
        codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
        auth_file = codex_home / "auth.json"
    if not auth_file.is_file():
        return {}
    return {"CODEX_AUTH_JSON_PATH": str(auth_file.resolve())}


def build_harbor_config(
    catalog: ProfileCatalog,
    profile_id: str,
    task_paths: Sequence[Path],
    *,
    profile_directory: Path,
    jobs_dir: Path,
    job_name: str,
) -> dict[str, Any]:
    """Build a job with the task's starting state and catalog's install policy."""
    profile = catalog.profile(profile_id)
    tasks = _resolve_tasks(task_paths)
    instructions: list[str] = []
    skills: list[str] = []
    servers: dict[str, dict[str, Any]] = {}
    codex_config: dict[str, Any] = {}
    agent_options: dict[str, Any] = {"version": CODEX_VERSION, "reasoning_effort": profile.reasoning_effort}
    if catalog.preinstalled_agent:
        agent_options["skip_install"] = True
    for component_id in profile.components:
        component = catalog.components[component_id]
        for path in component.instruction_paths:
            instruction = (profile_directory / path).resolve()
            if not instruction.is_file():
                raise ValueError(f"Benchmark instruction file not found: {instruction}")
            instructions.append(str(instruction))
        for path in component.skills:
            skill = (profile_directory / path).resolve()
            if not (skill / "SKILL.md").is_file():
                raise ValueError(f"Benchmark skill directory must contain SKILL.md: {skill}")
            skills.append(str(skill))
        for server in component.mcp_servers:
            if server.name in servers:
                raise ValueError(f"Duplicate benchmark MCP server name: {server.name}")
            args = [arg.replace("{runtime_root}", str(catalog.runtime_root)) for arg in server.args]
            servers[server.name] = {"transport": "stdio", "name": server.name, "command": server.command, "args": args}
        if component.codex_config_path is not None:
            path = profile_directory / component.codex_config_path
            with path.open("rb") as config_file:
                source = tomllib.load(config_file)
            for setting in _CODEX_SETTINGS:
                if setting in source:
                    if setting in codex_config:
                        raise ValueError(f"Duplicate benchmark Codex setting: {setting}")
                    codex_config[setting] = source[setting]
        if component.codex_hooks_path is not None:
            if "hooks" in codex_config:
                raise ValueError("Select one benchmark Codex hooks file per profile")
            codex_config["hooks"] = _load_hooks((profile_directory / component.codex_hooks_path).resolve(), catalog.runtime_root)
            codex_config["features"] = {"hooks": True}
            agent_options["dangerously_bypass_hook_trust"] = True

    if codex_config:
        agent_options["config"] = codex_config

    agent_env = _codex_auth_env()
    agent_route: dict[str, Any] = {"name": "codex"}
    if "hooks" in codex_config or "semble" in servers:
        agent_env["BENCHMARK_FOUNDATION_ROOT"] = str(catalog.runtime_root)
        agent_env["UV_PROJECT_ENVIRONMENT"] = str(catalog.runtime_root / ".venv")
        agent_route = {"import_path": PREFLIGHT_AGENT, "env": agent_env}
    elif agent_env:
        agent_route["env"] = agent_env

    job: dict[str, Any] = {
        "job_name": _PATH_IDENTIFIER.validate_python(job_name),
        "jobs_dir": str(jobs_dir.resolve()),
        "n_concurrent_trials": min(profile.max_concurrency, len(tasks)),
        "environment": {"type": "docker"},
        "tasks": tasks,
        "extra_instruction_paths": instructions,
        "agents": [{
            **agent_route,
            "model_name": profile.model,
            "override_timeout_sec": profile.timeout_seconds,
            "kwargs": agent_options,
            "skills": skills,
            "mcp_servers": list(servers.values()),
        }],
    }
    if profile.verifier_timeout_seconds is not None:
        job["verifier"] = {"override_timeout_sec": profile.verifier_timeout_seconds}
    return job
