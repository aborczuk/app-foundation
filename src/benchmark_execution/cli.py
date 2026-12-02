"""Run local Harbor benchmark tasks from an installed benchmark package."""

import argparse
import asyncio
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from benchmark_execution.config import load_profiles
from benchmark_execution.failure_summary import FAILURE_SUMMARY_FILE, collect_failures
from benchmark_execution.models import TaskRunIdentity
from benchmark_execution.results import collect_result, write_result
from benchmark_execution.runner import export_persisted_attempt, run_batch


def _parser() -> argparse.ArgumentParser:
    """Define the operator-facing inputs for a repeatable batch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Benchmark profile catalog in YAML")
    parser.add_argument("--profile", required=True, help="Configuration identifier from the catalog")
    parser.add_argument("--task", type=Path, action="append", required=True, help="Harbor task directory, repeatable")
    parser.add_argument("--output-dir", type=Path, required=True, help="Root directory for local benchmark results")
    parser.add_argument("--run-id", default=None, help="Run identifier (generated if omitted)")
    parser.add_argument("--wall-timeout", type=float, default=3600, help="Per-task wall-clock limit in seconds")
    parser.add_argument("--export-langfuse", action="store_true", help="Publish saved task results to Langfuse v4")
    return parser


def run_profile(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    """Run one profile and return its result code and machine-readable summary."""
    catalog_path = args.config.resolve()
    catalog = load_profiles(catalog_path)
    run_id = args.run_id if args.run_id is not None else uuid4().hex
    tasks = [path.resolve() for path in args.task]
    outcomes: Counter[str] = Counter()
    attempts = asyncio.run(run_batch(
        catalog, args.profile, tasks, profile_directory=catalog_path.parent,
        output_root=args.output_dir, run_id=run_id, wall_timeout_seconds=args.wall_timeout,
    ))
    bundles = []
    failures: dict[str, dict[str, object]] = {}
    for attempt in attempts:
        identity = TaskRunIdentity(
            run_id=run_id, task_id=attempt.task_id, configuration_id=args.profile, trace_id=attempt.trace_id,
        )
        result = collect_result(identity, attempt)
        bundles.append(write_result(result, attempt))
        groups = collect_failures(attempt.directory)
        evidence = attempt.directory / FAILURE_SUMMARY_FILE
        evidence.write_text(json.dumps([asdict(group) for group in groups], indent=2) + "\n", encoding="utf-8")
        failures[attempt.task_id] = {
            "count": sum(group.count for group in groups), "evidence": str(evidence),
            "top_failure": asdict(groups[0]) if groups else None,
        }
        outcomes[result.verifier_result.status] += 1

    summary = {
        "run_id": run_id,
        "configuration_id": args.profile,
        "result_directory": str(args.output_dir.resolve() / run_id / args.profile),
        "outcomes": dict(sorted(outcomes.items())),
        "tool_failures": failures,
    }
    if args.export_langfuse:
        model = catalog.profile(args.profile).model
        summary["langfuse_export"] = {
            attempt.task_id: export_persisted_attempt(attempt, bundle, model)
            for attempt, bundle in zip(attempts, bundles, strict=True)
        }
    return int(outcomes["passed"] != len(tasks)), summary


def _run(args: argparse.Namespace) -> int:
    """Run one profile and print its machine-readable summary."""
    code, summary = run_profile(args)
    print(json.dumps(summary))
    return code


def main() -> int:
    """Return distinct codes for unsuccessful outcomes, input errors, and interruption."""
    args = _parser().parse_args()
    try:
        return _run(args)
    except (OSError, ValueError) as error:
        print(f"Benchmark run failed. {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
