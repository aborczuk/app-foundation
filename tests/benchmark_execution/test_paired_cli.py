"""Tests for reproducible paired profile orchestration."""

import os
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

from benchmark_execution import cli, paired_cli


def _args(tmp_path: Path, task: Path) -> Namespace:
    """Build deterministic arguments shared by orchestration tests."""
    (tmp_path / "profiles.yaml").write_text("profiles: {}\n", encoding="utf-8")
    return Namespace(
        config=tmp_path / "profiles.yaml",
        task=[task],
        output_dir=tmp_path / "runs",
        control="baseline",
        variant="foundation",
        run_id="luna-high",
        wall_timeout=900,
        project_url="http://127.0.0.1:3000/project/local",
        env_file=None,
    )


def _catalog() -> SimpleNamespace:
    """Build matching baseline and Foundation test profiles."""
    profiles = {
        "baseline": SimpleNamespace(model="openai/gpt-6-luna", reasoning_effort="high", timeout_seconds=900, mode="baseline"),
        "foundation": SimpleNamespace(model="openai/gpt-6-luna", reasoning_effort="high", timeout_seconds=900, mode="foundation"),
    }
    return SimpleNamespace(profile=profiles.__getitem__)


def _configure_export(monkeypatch, base_url: str = "http://127.0.0.1:3000") -> None:
    """Provide deterministic private Langfuse settings for a paired run."""
    monkeypatch.setenv("LANGFUSE_BASE_URL", base_url)
    monkeypatch.setenv("LANGFUSE_PRIVATE_BASE_URL", base_url)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")


def test_env_file_loads_only_langfuse_settings_and_preserves_process_values(tmp_path, monkeypatch):
    """Map local Compose credentials without importing unrelated secrets."""
    for key in (
        "LANGFUSE_BASE_URL", "LANGFUSE_HOST", "LANGFUSE_PRIVATE_BASE_URL",
        "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "POSTGRES_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "process-secret")
    env_file = tmp_path / ".env.local"
    env_file.write_text(
        "# local service configuration\n"
        "POSTGRES_PASSWORD=database-secret\n"
        "LANGFUSE_INIT_PROJECT_PUBLIC_KEY='file-public' # local project\n"
        "LANGFUSE_INIT_PROJECT_SECRET_KEY=file-secret\n",
        encoding="utf-8",
    )

    paired_cli._load_langfuse_env_file(env_file, "http://127.0.0.1:3000/project/local")

    assert os.environ["LANGFUSE_BASE_URL"] == "http://127.0.0.1:3000"
    assert os.environ["LANGFUSE_PRIVATE_BASE_URL"] == "http://127.0.0.1:3000"
    assert os.environ["LANGFUSE_PUBLIC_KEY"] == "file-public"
    assert os.environ["LANGFUSE_SECRET_KEY"] == "process-secret"
    assert "POSTGRES_PASSWORD" not in os.environ


def test_parser_accepts_explicit_env_file(tmp_path):
    """Expose env-file loading on the paired benchmark command."""
    env_file = tmp_path / ".env.local"

    args = paired_cli._parser().parse_args(
        [
            "--config", "profiles.yaml", "--task", "task", "--output-dir", "runs",
            "--project-url", "http://127.0.0.1:3000/project/local", "--env-file", str(env_file),
        ]
    )

    assert args.env_file == env_file


def test_run_pair_uses_same_inputs_exports_and_saves_report_and_manifest(tmp_path, monkeypatch):
    """Run both profiles with matching inputs and retain comparison artifacts."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    calls = []
    reports = []
    _configure_export(monkeypatch)

    def run_profile(args):
        """Record each profile invocation and return a passing exported result."""
        calls.append(args)
        return 0, {"langfuse_export": {"task-1": "accepted"}, "outcomes": {"passed": 1}}

    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: {"reference": "pinned:one", "image_id": "sha256:abc"})
    monkeypatch.setattr(cli, "run_profile", run_profile)
    monkeypatch.setattr(paired_cli, "save_comparison", lambda *args: reports.append(args) or tmp_path / "report.html")

    code, manifest = paired_cli.run_pair(_args(tmp_path, task))

    assert code == 0
    assert [call.profile for call in calls] == ["baseline", "foundation"]
    assert all(call.export_langfuse for call in calls)
    assert all(call.task == calls[0].task and call.run_id == calls[0].run_id for call in calls)
    assert manifest["export_ok"] is True
    runner_fingerprint = manifest["runner_fingerprint"]
    assert isinstance(runner_fingerprint, dict)
    assert set(runner_fingerprint) == {"package_sha256", "pyproject_sha256", "uv_lock_sha256"}
    assert len(reports) == 1
    assert (tmp_path / "runs" / "luna-high" / "paired-run.json").is_file()


def test_run_pair_fails_when_trace_export_is_rejected_but_keeps_report(tmp_path, monkeypatch):
    """Return failure for a rejected trace while preserving the local report."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    reports = []
    _configure_export(monkeypatch)

    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: {"reference": "pinned:one", "image_id": "sha256:abc"})
    monkeypatch.setattr(
        cli,
        "run_profile",
        lambda args: (0, {"langfuse_export": {"task-1": "trace_request_failed"}, "outcomes": {"passed": 1}}),
    )
    monkeypatch.setattr(paired_cli, "save_comparison", lambda *args: reports.append(args) or tmp_path / "report.html")

    code, manifest = paired_cli.run_pair(_args(tmp_path, task))

    assert code == 1
    assert manifest["export_ok"] is False
    assert len(reports) == 1


def test_run_pair_rejects_different_models_before_starting_trials(tmp_path, monkeypatch):
    """Reject model mismatches before invoking Harbor."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    catalog = _catalog()
    catalog.profile("foundation").model = "openai/gpt-6.2-sol"
    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: catalog)
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: {"reference": "pinned:one", "image_id": "sha256:abc"})
    monkeypatch.setattr(cli, "run_profile", lambda _: (_ for _ in ()).throw(AssertionError("trial must not start")))

    try:
        paired_cli.run_pair(_args(tmp_path, task))
    except ValueError as error:
        assert "same model" in str(error)
    else:
        raise AssertionError("mismatched model was accepted")


def test_run_pair_stops_if_any_task_input_changes_between_profiles(tmp_path, monkeypatch):
    """Prevent the second trial when an instruction changes after control."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    instruction = task / "instruction.md"
    instruction.write_text("first version", encoding="utf-8")
    calls = []
    _configure_export(monkeypatch)

    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: {"reference": "pinned:one", "image_id": "sha256:abc"})

    def run_profile(args):
        """Change a task input after the control profile completes."""
        calls.append(args.profile)
        instruction.write_text("changed after control", encoding="utf-8")
        return 0, {"langfuse_export": {"task-1": "accepted"}, "outcomes": {"passed": 1}}

    monkeypatch.setattr(cli, "run_profile", run_profile)
    code, manifest = paired_cli.run_pair(_args(tmp_path, task))

    assert code == 2
    assert calls == ["baseline"]
    assert isinstance(manifest["input_error"], str)
    assert "task inputs" in manifest["input_error"]


def test_run_pair_refuses_to_overwrite_existing_run(tmp_path, monkeypatch):
    """Protect evidence from a prior run with the same identifier."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    existing = tmp_path / "runs" / "luna-high"
    existing.mkdir(parents=True)
    _configure_export(monkeypatch)
    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: {"reference": "pinned:one", "image_id": "sha256:abc"})
    monkeypatch.setattr(cli, "run_profile", lambda _: (_ for _ in ()).throw(AssertionError("trial must not start")))

    try:
        paired_cli.run_pair(_args(tmp_path, task))
    except ValueError as error:
        assert "fresh run ID" in str(error)
    else:
        raise AssertionError("existing run output was accepted")


def test_run_pair_rejects_missing_export_settings_before_starting_trials(tmp_path, monkeypatch):
    """Fail before Harbor or output creation when required Langfuse settings are absent."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    for key in ("LANGFUSE_BASE_URL", "LANGFUSE_HOST", "LANGFUSE_PRIVATE_BASE_URL",
                "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: (_ for _ in ()).throw(AssertionError("Docker inspection must not run")))
    monkeypatch.setattr(cli, "run_profile", lambda _: (_ for _ in ()).throw(AssertionError("Harbor must not run")))

    try:
        paired_cli.run_pair(_args(tmp_path, task))
    except ValueError as error:
        assert "configuration_missing" in str(error)
    else:
        raise AssertionError("missing Langfuse settings were accepted")

    assert not (tmp_path / "runs").exists()


def test_run_pair_rejects_export_endpoint_different_from_report_project(tmp_path, monkeypatch):
    """Reject a destination mismatch before invoking Docker or creating run output."""
    task = tmp_path / "task-1"
    task.mkdir()
    (task / "task.toml").write_text("[environment]\ndocker_image = 'pinned:one'\n", encoding="utf-8")
    _configure_export(monkeypatch, "http://127.0.0.1:3001")
    monkeypatch.setattr(paired_cli, "load_profiles", lambda _: _catalog())
    monkeypatch.setattr(paired_cli, "_image_identity", lambda _: (_ for _ in ()).throw(AssertionError("Docker inspection must not run")))
    monkeypatch.setattr(cli, "run_profile", lambda _: (_ for _ in ()).throw(AssertionError("Harbor must not run")))

    try:
        paired_cli.run_pair(_args(tmp_path, task))
    except ValueError as error:
        assert "must match" in str(error)
    else:
        raise AssertionError("mismatched Langfuse destination was accepted")

    assert not (tmp_path / "runs").exists()
