"""Run and compare two benchmark profiles against identical task inputs."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import uuid4

from pydantic import TypeAdapter

from benchmark_execution import cli
from benchmark_execution.codex_plugin_export import CodexPluginExportError, ensure_codex_plugin_bundle
from benchmark_execution.comparison import save_comparison, validate_project_url
from benchmark_execution.config import load_profiles
from benchmark_execution.langfuse_export import LangfuseExportError, LangfuseSettings
from benchmark_execution.models import PathIdentifier

_IDENTIFIER = TypeAdapter(PathIdentifier)


def _parser() -> argparse.ArgumentParser:
    """Define one-command paired benchmark inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Benchmark profile catalog in YAML")
    parser.add_argument("--task", type=Path, action="append", required=True, help="Harbor task directory, repeatable")
    parser.add_argument("--output-dir", type=Path, required=True, help="Root directory for saved runs")
    parser.add_argument("--control", default="baseline", help="Control profile; defaults to baseline")
    parser.add_argument("--variant", default="foundation", help="Variant profile; defaults to foundation")
    parser.add_argument("--run-id", default=None, help="Run identifier (generated if omitted)")
    parser.add_argument("--wall-timeout", type=float, default=3600, help="Per-task wall-clock limit in seconds")
    parser.add_argument("--project-url", help="Langfuse project URL or service URL; inferred from env when omitted")
    parser.add_argument("--env-file", type=Path, help="Load Langfuse settings from a local env file")
    return parser


_ENV_FILE_KEYS = {
    "LANGFUSE_BASE_URL", "LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY",
    "LANGFUSE_PRIVATE_BASE_URL", "LANGFUSE_PROJECT_URL", "LANGFUSE_INIT_PROJECT_ID",
    "LANGFUSE_INIT_PROJECT_PUBLIC_KEY", "LANGFUSE_INIT_PROJECT_SECRET_KEY", "LANGFUSE_CODEX_BUNDLE",
}


def _load_langfuse_env_file(path: Path, project_url: str | None = None) -> None:
    """Load supported Langfuse settings without overriding the process environment."""
    aliases = {
        "LANGFUSE_INIT_PROJECT_PUBLIC_KEY": "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_INIT_PROJECT_SECRET_KEY": "LANGFUSE_SECRET_KEY",
    }
    parsed: dict[str, str] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise ValueError(f"Invalid Langfuse env file entry at line {line_number}")
        if key not in _ENV_FILE_KEYS:
            continue
        if not separator:
            raise ValueError(f"Invalid Langfuse env-file entry at line {line_number}")
        value = value.strip()
        if value[:1] in {"'", '"'}:
            closing_quote = value.find(value[0], 1)
            suffix = value[closing_quote + 1:].strip() if closing_quote >= 0 else ""
            if closing_quote < 0 or (suffix and not suffix.startswith("#")):
                raise ValueError(f"Invalid quoted Langfuse env-file value at line {line_number}")
            value = value[1:closing_quote]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        parsed[key] = value
    for key, value in parsed.items():
        os.environ.setdefault(key, value)
    for alias, canonical in aliases.items():
        if canonical not in os.environ and alias in parsed:
            os.environ[canonical] = parsed[alias]
    if project_url:
        parsed_url = urlsplit(project_url)
        origin = f"{parsed_url.scheme}://{parsed_url.netloc}"
        os.environ.setdefault("LANGFUSE_BASE_URL", origin)
        os.environ.setdefault("LANGFUSE_PRIVATE_BASE_URL", origin)


def _resolve_project_url(project_url: str | None) -> str:
    """Resolve a Langfuse project page from an explicit URL or configured project ID."""
    candidate = project_url or os.environ.get("LANGFUSE_PROJECT_URL")
    project_id = os.environ.get("LANGFUSE_INIT_PROJECT_ID")
    if candidate:
        parsed = urlsplit(candidate)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        os.environ.setdefault("LANGFUSE_BASE_URL", origin)
        os.environ.setdefault("LANGFUSE_PRIVATE_BASE_URL", origin)
        if parsed.path.startswith("/project/"):
            return candidate
        if parsed.path not in {"", "/"} or not project_id:
            raise ValueError("Set --project-url to a Langfuse /project/<id> page or configure LANGFUSE_INIT_PROJECT_ID")
        base = f"{parsed.scheme}://{parsed.netloc}"
        return f"{base}/project/{quote(project_id, safe='')}"

    base_url = (os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST")
                or os.environ.get("LANGFUSE_PRIVATE_BASE_URL"))
    if not base_url and project_id:
        base_url = "http://127.0.0.1:3000"
        os.environ.setdefault("LANGFUSE_BASE_URL", base_url)
        os.environ.setdefault("LANGFUSE_PRIVATE_BASE_URL", base_url)
    if base_url and project_id:
        parsed = urlsplit(base_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        os.environ.setdefault("LANGFUSE_BASE_URL", origin)
        os.environ.setdefault("LANGFUSE_PRIVATE_BASE_URL", origin)
        return f"{origin}/project/{quote(project_id, safe='')}"
    raise ValueError("Set --project-url or provide LANGFUSE_PROJECT_URL and LANGFUSE_INIT_PROJECT_ID")


def _task_hash(path: Path) -> str:
    """Fingerprint task paths, modes, links, and bytes in stable order."""
    digest = hashlib.sha256()
    for root, directories, filenames in os.walk(path, followlinks=False):
        directories.sort()
        for directory in tuple(directories):
            entry = Path(root) / directory
            if entry.is_symlink():
                directories.remove(directory)
                relative_path = entry.relative_to(path).as_posix().encode("utf-8")
                content = os.readlink(entry).encode("utf-8")
                digest.update(b"L")
                digest.update(len(relative_path).to_bytes(8, "big"))
                digest.update(relative_path)
                digest.update(len(content).to_bytes(8, "big"))
                digest.update(content)
            else:
                relative_path = entry.relative_to(path).as_posix().encode("utf-8")
                digest.update(b"D")
                digest.update(len(relative_path).to_bytes(8, "big"))
                digest.update(relative_path)
        for filename in sorted(filenames):
            file_path = Path(root) / filename
            relative_path = file_path.relative_to(path).as_posix().encode("utf-8")
            digest.update(b"L" if file_path.is_symlink() else b"F")
            digest.update(file_path.lstat().st_mode.to_bytes(4, "big"))
            digest.update(len(relative_path).to_bytes(8, "big"))
            digest.update(relative_path)
            if file_path.is_symlink():
                content = os.readlink(file_path).encode("utf-8")
            else:
                content = file_path.read_bytes()
            digest.update(len(content).to_bytes(8, "big"))
            digest.update(content)
    return digest.hexdigest()


def _runner_fingerprint() -> dict[str, str]:
    """Fingerprint the installed source package and its project dependency locks."""
    project_root = Path(__file__).resolve().parents[2]
    package_root = project_root / "src" / "benchmark_execution"
    source_digest = hashlib.sha256()
    for source in sorted(package_root.rglob("*.py")):
        relative_path = source.relative_to(project_root).as_posix().encode("utf-8")
        content = source.read_bytes()
        source_digest.update(len(relative_path).to_bytes(8, "big"))
        source_digest.update(relative_path)
        source_digest.update(len(content).to_bytes(8, "big"))
        source_digest.update(content)
    return {
        "package_sha256": source_digest.hexdigest(),
        "pyproject_sha256": hashlib.sha256((project_root / "pyproject.toml").read_bytes()).hexdigest(),
        "uv_lock_sha256": hashlib.sha256((project_root / "uv.lock").read_bytes()).hexdigest(),
    }


def _image_identity(path: Path) -> dict[str, str]:
    """Resolve the task's Docker image reference to its local immutable image ID."""
    task = tomllib.loads((path / "task.toml").read_text(encoding="utf-8"))
    image = task.get("environment", {}).get("docker_image")
    if not isinstance(image, str) or not image:
        raise ValueError(f"Task {path.name} has no environment.docker_image in task.toml")
    result = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        check=False,
        capture_output=True,
        text=True,
    )
    image_id = result.stdout.strip()
    if result.returncode or not image_id:
        raise ValueError(f"Docker image {image!r} for task {path.name} is not available locally")
    return {"reference": image, "image_id": image_id}


def _write_manifest(path: Path, manifest: dict[str, object]) -> None:
    """Persist progress so failed or interrupted pairs remain inspectable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def _validate_export_preflight(project_url: str) -> None:
    """Reject missing or mismatched Langfuse settings before starting Harbor."""
    try:
        settings = LangfuseSettings.from_environment(os.environ)
        ensure_codex_plugin_bundle()
        project = urlsplit(project_url)
        project_port = project.port or 80
    except LangfuseExportError as error:
        raise ValueError(f"Langfuse export preflight failed: {error}") from None
    except CodexPluginExportError as error:
        raise ValueError(f"Langfuse trace export preflight failed: {error}") from None
    except ValueError:
        raise ValueError("Langfuse export preflight failed: invalid project URL") from None

    endpoint = settings.endpoint
    endpoint_port = endpoint.port if endpoint.port is not None else (443 if endpoint.scheme == "https" else 80)
    if (endpoint.scheme, endpoint.hostname, endpoint_port) != (project.scheme, project.hostname, project_port):
        raise ValueError("Langfuse export endpoint must match the private loopback project URL")


def run_pair(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    """Run both profiles sequentially, export traces, save comparisons and a manifest."""
    env_file = getattr(args, "env_file", None)
    if env_file is not None:
        _load_langfuse_env_file(env_file, getattr(args, "project_url", None))
    project_url = _resolve_project_url(getattr(args, "project_url", None))
    catalog_path = args.config.resolve()
    catalog = load_profiles(catalog_path)
    control = catalog.profile(args.control)
    variant = catalog.profile(args.variant)
    if args.control == args.variant:
        raise ValueError("Control and variant profiles must differ")
    if control.model != variant.model or control.reasoning_effort != variant.reasoning_effort:
        raise ValueError("Paired profiles must use the same model and reasoning effort")
    if control.timeout_seconds != variant.timeout_seconds:
        raise ValueError("Paired profiles must use the same model timeout")
    if control.mode != "baseline":
        raise ValueError("Control profile must use baseline mode")
    validate_project_url(project_url)
    _validate_export_preflight(project_url)

    tasks = [path.resolve() for path in args.task]
    if len({path.name for path in tasks}) != len(tasks):
        raise ValueError("Task directory names must be unique within a pair")
    for task in tasks:
        _IDENTIFIER.validate_python(task.name)
    task_hashes = {path.name: _task_hash(path) for path in tasks}
    task_images = {path.name: _image_identity(path) for path in tasks}
    catalog_hash = hashlib.sha256(catalog_path.read_bytes()).hexdigest()
    runner_fingerprint = _runner_fingerprint()
    run_id = _IDENTIFIER.validate_python(args.run_id or uuid4().hex)
    output_dir = args.output_dir.resolve()
    profiles_manifest: dict[str, object] = {}
    manifest: dict[str, object] = {
        "run_id": run_id,
        "model": control.model,
        "reasoning_effort": control.reasoning_effort,
        "wall_timeout_seconds": args.wall_timeout,
        "task_manifest_sha256": task_hashes,
        "task_images": task_images,
        "catalog_sha256": catalog_hash,
        "runner_fingerprint": runner_fingerprint,
        "profiles": profiles_manifest,
        "reports": [],
    }
    manifest_path = output_dir / run_id / "paired-run.json"
    if manifest_path.exists() or manifest_path.parent.exists():
        raise ValueError(f"Run output already exists for {run_id}; choose a fresh run ID")
    _write_manifest(manifest_path, manifest)

    profile_summaries: dict[str, dict[str, object]] = {}
    result_codes: dict[str, int] = {}
    try:
        for profile_id in (args.control, args.variant):
            manifest["current_profile"] = profile_id
            try:
                current_images = {path.name: _image_identity(path) for path in tasks}
            except (OSError, ValueError) as error:
                manifest["input_error"] = str(error)
                _write_manifest(manifest_path, manifest)
                return 2, manifest
            if ({path.name: _task_hash(path) for path in tasks} != task_hashes
                    or current_images != task_images
                    or hashlib.sha256(catalog_path.read_bytes()).hexdigest() != catalog_hash
                    or _runner_fingerprint() != runner_fingerprint):
                manifest["input_error"] = "Benchmark catalog, task inputs, Docker image, or runner changed between paired runs"
                _write_manifest(manifest_path, manifest)
                return 2, manifest
            code, summary = cli.run_profile(argparse.Namespace(
                config=catalog_path,
                profile=profile_id,
                task=tasks,
                output_dir=output_dir,
                run_id=run_id,
                wall_timeout=args.wall_timeout,
                export_langfuse=True,
            ))
            profile_summaries[profile_id] = summary
            result_codes[profile_id] = code
            profiles_manifest[profile_id] = {"exit_code": code, **summary}
            _write_manifest(manifest_path, manifest)
    except KeyboardInterrupt:
        manifest["interrupted"] = True
        _write_manifest(manifest_path, manifest)
        raise

    reports = [
        str(save_comparison(output_dir, run_id, path.name, args.control, args.variant, project_url))
        for path in tasks
    ]
    manifest["reports"] = reports
    _write_manifest(manifest_path, manifest)

    export_ok = True
    for summary in profile_summaries.values():
        exports = summary.get("langfuse_export")
        if not isinstance(exports, dict) or not exports or any(value != "accepted" for value in exports.values()):
            export_ok = False
    status = 0 if all(code == 0 for code in result_codes.values()) and export_ok else 1
    manifest["export_ok"] = export_ok
    manifest["success"] = status == 0
    _write_manifest(manifest_path, manifest)
    return status, manifest


def main(argv: list[str] | None = None) -> int:
    """Run one controlled pair and print the saved manifest location."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        code, manifest = run_pair(args)
    except (OSError, ValueError) as error:
        print(f"Paired benchmark failed before completion. {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Paired benchmark interrupted; progress is saved in paired-run.json", file=sys.stderr)
        return 130
    print(json.dumps(manifest, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
