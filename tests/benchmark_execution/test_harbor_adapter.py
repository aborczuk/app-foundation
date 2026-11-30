"""Exercise the pinned Harbor job configuration contract."""

from pathlib import Path

import pytest

from benchmark_execution.config import ProfileCatalog
from benchmark_execution.harbor_adapter import build_harbor_config


def _catalog() -> ProfileCatalog:
    """Supply base and variant inputs with distinct container behavior."""
    settings = {"model": "openai/gpt-6.2-sol", "reasoning_effort": "medium", "timeout_seconds": 15}
    return ProfileCatalog.model_validate({
        "components": {
            "instructions": {"instruction_paths": ["AGENTS.md"]},
            "workflow": {
                "skills": ["skills/workflow"],
                "mcp_servers": [{"name": "workflow", "command": "workflow-mcp", "args": ["serve"]}],
            },
        },
        "profiles": [
            dict(settings, configuration_id="base", mode="baseline"),
            dict(
                settings,
                configuration_id="full",
                mode="foundation",
                components=["instructions", "workflow"],
                max_concurrency=2,
                verifier_timeout_seconds=90,
            ),
            dict(
                settings,
                configuration_id="no-workflow",
                mode="ablation",
                base_profile="full",
                components=["instructions"],
            ),
        ],
    })


def _task(root: Path, name: str) -> Path:
    """Create a directory with a Harbor task definition marker."""
    path = root / name
    path.mkdir(parents=True)
    (path / "task.toml").touch()
    return path


def test_maps_identical_tasks_to_distinct_variants(tmp_path: Path) -> None:
    """Map task inputs, agent pins, component selection, and runtime bounds."""
    (tmp_path / "AGENTS.md").write_text("Instructions", encoding="utf-8")
    skill = tmp_path / "skills" / "workflow"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# Workflow", encoding="utf-8")
    tasks = [_task(tmp_path, "task-a"), _task(tmp_path, "task-b")]
    options = {"profile_directory": tmp_path, "jobs_dir": tmp_path / "jobs", "job_name": "trial"}
    catalog = _catalog()
    base = build_harbor_config(catalog, "base", tasks, **options)
    full = build_harbor_config(catalog, "full", tasks, **options)
    reduced = build_harbor_config(catalog, "no-workflow", tasks, **options)

    assert [base["tasks"], full["tasks"], reduced["tasks"]] == [[{"path": str(path)} for path in tasks]] * 3
    assert full["environment"] == {"type": "docker"}
    assert full["job_name"] == "trial"
    assert full["jobs_dir"] == str(tmp_path / "jobs")
    assert full["n_concurrent_trials"] == 2
    assert full["verifier"] == {"override_timeout_sec": 90}
    agent = full["agents"][0]
    assert agent["name"] == "codex"
    assert agent["model_name"] == "openai/gpt-6.2-sol"
    assert agent["override_timeout_sec"] == 15
    assert agent["kwargs"] == {"version": "0.171.0", "reasoning_effort": "medium"}
    assert agent["skills"] == [str(skill)]
    assert agent["mcp_servers"] == [
        {"name": "workflow", "transport": "stdio", "command": "workflow-mcp", "args": ["serve"]},
    ]
    assert full["extra_instruction_paths"] == reduced["extra_instruction_paths"] == [str(tmp_path / "AGENTS.md")]
    assert base["extra_instruction_paths"] == []
    assert base["agents"][0]["skills"] == reduced["agents"][0]["skills"] == []
    assert base["agents"][0]["mcp_servers"] == reduced["agents"][0]["mcp_servers"] == []
    assert "verifier" not in base
    assert "env" not in agent


def test_rejects_missing_inputs_and_duplicate_tasks(tmp_path: Path) -> None:
    """Stop before dispatch when required paths or identities are unavailable."""
    task = _task(tmp_path, "task-a")
    options = {"profile_directory": tmp_path, "jobs_dir": tmp_path / "jobs", "job_name": "trial"}
    catalog = _catalog()
    with pytest.raises(ValueError, match="Select at least one"):
        build_harbor_config(catalog, "base", [], **options)
    with pytest.raises(ValueError, match="Duplicate Harbor task ID"):
        build_harbor_config(catalog, "base", [task, _task(tmp_path / "other", "task-a")], **options)
    with pytest.raises(ValueError, match="task.toml"):
        build_harbor_config(catalog, "base", [tmp_path], **options)
    with pytest.raises(ValueError, match="Benchmark instruction file"):
        build_harbor_config(catalog, "full", [task], **options)
