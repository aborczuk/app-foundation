"""Exercise the pinned Harbor job configuration contract."""

from pathlib import Path

import pytest

from benchmark_execution.config import ProfileCatalog, load_profiles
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


def test_foundation_passes_native_codex_settings_and_portable_hooks(tmp_path: Path) -> None:
    """Use the preinstalled toolchain in every arm and apply only selected settings."""
    profile_directory = Path(__file__).resolve().parents[2] / "config"
    catalog = load_profiles(profile_directory / "benchmark_profiles.example.yaml")
    catalog = ProfileCatalog.model_validate({**catalog.model_dump(), "runtime_root": "/opt/shared runtime"})
    tasks = [_task(tmp_path, "task-a")]
    options = {"profile_directory": profile_directory, "jobs_dir": tmp_path / "jobs", "job_name": "trial"}
    base_job = build_harbor_config(catalog, "baseline", tasks, **options)
    full_job = build_harbor_config(catalog, "foundation", tasks, **options)
    reduced_job = build_harbor_config(catalog, "foundation-minus-semble", tasks, **options)
    hooks_job = build_harbor_config(catalog, "hooks-and-limits", tasks, **options)
    readers_job = build_harbor_config(catalog, "foundation-readers", tasks, **options)
    base, full, reduced, hooks_only = (job["agents"][0] for job in (base_job, full_job, reduced_job, hooks_job))

    for job in (base_job, full_job, reduced_job, hooks_job, readers_job):
        assert "extra_instructions" not in job
        assert job["tasks"] == base_job["tasks"]
    assert full_job["extra_instruction_paths"] == reduced_job["extra_instruction_paths"] == [
        str(profile_directory.parent / "AGENTS.md")
    ]
    assert base_job["extra_instruction_paths"] == hooks_job["extra_instruction_paths"] == readers_job["extra_instruction_paths"] == []

    for agent in (base, full, reduced, hooks_only):
        assert agent["kwargs"]["skip_install"] is True
    assert "config" not in base["kwargs"]
    assert "dangerously_bypass_hook_trust" not in base["kwargs"]
    config = full["kwargs"]["config"]
    assert full["kwargs"]["dangerously_bypass_hook_trust"] is True
    assert config["model_auto_compact_token_limit"] == 120_000
    assert config["tool_output_token_limit"] == 4000
    assert "CRITICAL EXECUTION STATE" in config["compact_prompt"]
    assert config["features"] == {"hooks": True}
    assert set(config["hooks"]) == {"PreToolUse"}
    assert config["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("'/opt/shared runtime/scripts/hook_pretool_dispatch.py'")
    servers = {server["name"]: server for server in full["mcp_servers"]}
    assert servers["semble"]["args"][2] == servers["codebase-lsp"]["args"][2] == "/opt/shared runtime"
    assert readers_job["agents"][0]["mcp_servers"] == [servers["semble"]]
    assert servers["codegraph"] == {
        "name": "codegraph",
        "transport": "stdio",
        "command": "env",
        "args": [
            "CODEGRAPH_MCP_TOOLS=explore,search,callers,callees,impact,status",
            "codegraph", "serve", "--mcp", "--no-telemetry", "--path", ".",
        ],
    }
    assert base["mcp_servers"] == []
    assert base["name"] == "codex"
    assert "import_path" not in base
    assert full["import_path"] == readers_job["agents"][0]["import_path"]
    assert full["import_path"] == "benchmark_execution.harbor_preflight:PreflightCodex"
    assert full["env"]["UV_PROJECT_ENVIRONMENT"] == "/opt/shared runtime/.venv"
    assert "UV_PROJECT_ENVIRONMENT" not in base.get("env", {})
    assert "name" not in full
    assert reduced["kwargs"] == full["kwargs"]
    assert hooks_only["kwargs"] == full["kwargs"]
    assert hooks_only["mcp_servers"] == []


def test_maps_identical_tasks_to_distinct_variants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Map task inputs, agent pins, component selection, and runtime bounds."""
    monkeypatch.setenv("CODEX_AUTH_JSON_PATH", str(tmp_path / "missing-auth.json"))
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
    assert "extra_instructions" not in full
    assert base["agents"][0]["skills"] == reduced["agents"][0]["skills"] == []
    assert base["agents"][0]["mcp_servers"] == reduced["agents"][0]["mcp_servers"] == []
    assert "verifier" not in base
    assert "env" not in agent


def test_forwards_existing_codex_login_to_both_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Select the same existing Codex login for baseline and Foundation trials."""
    auth_file = tmp_path / "auth.json"
    auth_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("CODEX_AUTH_JSON_PATH", str(auth_file))
    profile_directory = Path(__file__).resolve().parents[2] / "config"
    catalog = load_profiles(profile_directory / "benchmark_profiles.example.yaml")
    options = {
        "profile_directory": profile_directory,
        "jobs_dir": tmp_path / "jobs",
        "job_name": "trial",
    }
    task = _task(tmp_path, "task-a")

    baseline = build_harbor_config(catalog, "baseline", [task], **options)["agents"][0]
    foundation = build_harbor_config(catalog, "foundation", [task], **options)["agents"][0]

    assert baseline["env"]["CODEX_AUTH_JSON_PATH"] == str(auth_file.resolve())
    assert foundation["env"]["CODEX_AUTH_JSON_PATH"] == str(auth_file.resolve())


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
