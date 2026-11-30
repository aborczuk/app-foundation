"""Map the benchmark catalog to the pinned Harbor CLI's job configuration."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from benchmark_execution.config import ProfileCatalog
from benchmark_execution.models import PathIdentifier

HARBOR_VERSION = "0.27.0"
CODEX_VERSION = "0.171.0"
_PATH_IDENTIFIER = TypeAdapter(PathIdentifier)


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


def build_harbor_config(
    catalog: ProfileCatalog,
    profile_id: str,
    task_paths: Sequence[Path],
    *,
    profile_directory: Path,
    jobs_dir: Path,
    job_name: str,
) -> dict[str, Any]:
    """Build a credential-free job using the task's original starting state and verifier."""
    profile = catalog.profile(profile_id)
    tasks = _resolve_tasks(task_paths)
    instructions: list[str] = []
    skills: list[str] = []
    servers: dict[str, dict[str, Any]] = {}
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
            servers[server.name] = {"transport": "stdio", **server.model_dump(mode="json")}

    job: dict[str, Any] = {
        "job_name": _PATH_IDENTIFIER.validate_python(job_name),
        "jobs_dir": str(jobs_dir.resolve()),
        "n_concurrent_trials": min(profile.max_concurrency, len(tasks)),
        "environment": {"type": "docker"},
        "tasks": tasks,
        "extra_instruction_paths": instructions,
        "agents": [{
            "name": "codex",
            "model_name": profile.model,
            "override_timeout_sec": profile.timeout_seconds,
            "kwargs": {"version": CODEX_VERSION, "reasoning_effort": profile.reasoning_effort},
            "skills": skills,
            "mcp_servers": list(servers.values()),
        }],
    }
    if profile.verifier_timeout_seconds is not None:
        job["verifier"] = {"override_timeout_sec": profile.verifier_timeout_seconds}
    return job
