"""Run local Harbor benchmark tasks from a profile catalog."""

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path
from uuid import uuid4

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import format_trace_id

from benchmark_execution.config import load_profiles
from benchmark_execution.models import TaskRunIdentity
from benchmark_execution.results import collect_result, write_result
from benchmark_execution.runner import run_batch


def _parser() -> argparse.ArgumentParser:
    """Define the operator-facing inputs for a repeatable batch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Benchmark profile catalog in YAML")
    parser.add_argument("--profile", required=True, help="Configuration identifier from the catalog")
    parser.add_argument("--task", type=Path, action="append", required=True, help="Harbor task directory, repeatable")
    parser.add_argument("--output-dir", type=Path, required=True, help="Root directory for local benchmark results")
    parser.add_argument("--run-id", default=None, help="Run identifier (generated if omitted)")
    parser.add_argument("--wall-timeout", type=float, default=3600, help="Per-task wall-clock limit in seconds")
    return parser


def _run(args: argparse.Namespace) -> int:
    """Run the requested tasks, write their bundles, and print the result directory and counts."""
    catalog_path = args.config.resolve()
    catalog = load_profiles(catalog_path)
    run_id = args.run_id if args.run_id is not None else uuid4().hex
    tasks = [path.resolve() for path in args.task]
    provider = TracerProvider()
    tracer = provider.get_tracer("app-foundation.benchmark")
    roots = [tracer.start_span("benchmark.task") for _ in tasks]
    outcomes: Counter[str] = Counter()
    try:
        attempts = asyncio.run(run_batch(
            catalog, args.profile, tasks, profile_directory=catalog_path.parent,
            output_root=args.output_dir, run_id=run_id, wall_timeout_seconds=args.wall_timeout,
        ))
        for attempt, root in zip(attempts, roots, strict=True):
            identity = TaskRunIdentity(
                run_id=run_id, task_id=attempt.task_id, configuration_id=args.profile,
                trace_id=format_trace_id(root.get_span_context().trace_id),
            )
            result = collect_result(identity, attempt)
            write_result(result, attempt)
            outcomes[result.verifier_result.status] += 1
    finally:
        for root in roots:
            root.end()
        provider.shutdown()

    print(json.dumps({
        "run_id": run_id,
        "configuration_id": args.profile,
        "result_directory": str(args.output_dir.resolve() / run_id / args.profile),
        "outcomes": dict(sorted(outcomes.items())),
    }))
    return int(outcomes["passed"] != len(tasks))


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
