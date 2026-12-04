"""Save a side-by-side HTML comparison from two persisted Harbor result bundles."""

import argparse
import json
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from pydantic import TypeAdapter

from benchmark_execution.codex_timings import TIMING_FILE, CodexTimings
from benchmark_execution.failure_summary import collect_failures
from benchmark_execution.models import BenchmarkResult, PathIdentifier

_IDENTIFIER = TypeAdapter(PathIdentifier)
_STYLE = """
body {font: 15px/1.5 system-ui, sans-serif; margin: 2rem auto; padding: 0 1rem; max-width: 104rem;
      color: #182232; background: #fafbfc;}
h1, h2 {line-height: 1.15;}
a {color: #174eaa;}
table {border-collapse: collapse; width: 100%; background: white;}
td, th {padding: .5rem .65rem; text-align: left; border-bottom: 1px solid #dce1e8;}
.number {text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap;}
.pair {display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem;}
.scroll {overflow: auto;}
@media (max-width: 850px) {.pair {grid-template-columns: 1fr;}}
"""


def _value(value: object) -> str:
    """Format measured values and preserve the difference between missing data and zero."""
    return "Unavailable" if value is None else escape(f"{value:,}" if isinstance(value, int) else str(value))


def _seconds(value: float | None) -> str:
    """Show measured seconds to millisecond precision."""
    return "Unavailable" if value is None else f"{value:.3f} s"


def _payload_details(value: str | None, label: str) -> str:
    """Render full tool content in a closed, expandable cell."""
    if value is None:
        return "—"
    return (f"<details><summary>{label}</summary><pre style='white-space:pre-wrap;max-width:48rem'>"
            f"{escape(value)}</pre></details>")


def _summary(result: BenchmarkResult) -> dict[str, str]:
    """Read authoritative totals, phase measurements, and the native verifier result."""
    totals = result.usage_totals
    values = {
        "Wall time": _seconds(result.wall_clock_seconds),
        "Input tokens (all)": _value(totals.input_tokens),
        "Input tokens (cached)": _value(totals.cached_input_tokens),
        "Output tokens": _value(totals.output_tokens),
        "Cost (USD)": _value(totals.cost_usd),
        "Verifier status": _value(result.verifier_result.status),
    }
    values.update({f"Verifier reward · {name}": _value(reward) for name, reward in result.verifier_result.rewards.items()})
    for component in result.component_breakdown:
        if component.component == "harbor" and component.phase:
            values[f"Harbor · {component.phase.replace('_', ' ')}"] = _seconds(component.elapsed_seconds)
    return values


def _payload_details(value: str | None, label: str) -> str:
    """Render full tool content in a closed, expandable cell."""
    if value is None:
        return "—"
    return (f"<details><summary>{label}</summary><pre style='white-space:pre-wrap;max-width:48rem'>"
            f"{escape(value)}</pre></details>")


def _timeline(profile: str, evidence: CodexTimings) -> str:
    """Display timestamped model and tool observations and tell the reader about coverage gaps."""
    rows = []
    first = min((interval.start_ms for interval in evidence.intervals), default=0)
    for item in evidence.intervals:
        tokens = item.tokens
        numbers = [_seconds((item.start_ms - first) / 1000),
                   _seconds(item.duration_ms / 1000 if item.duration_ms is not None else None),
                   _value(tokens.input_tokens) if tokens else "—", _value(tokens.cached_input_tokens) if tokens else "—",
                   _value(tokens.output_tokens) if tokens else "—"]
        cells = "".join(f'<td class="number">{value}</td>' for value in numbers)
        indent = "↳ " if item.parent_id else ""
        if item.kind == "model":
            label = f"Model · {item.name}"
        else:
            label = f"{indent}{'Outer tool' if item.layer == 'outer' else 'Nested tool'} · {item.name}"
        payload_cells = (f"<td>{_payload_details(item.input, 'View input')}</td>"
                         f"<td>{_payload_details(item.output, 'View output')}</td>")
        rows.append(f"<tr><th scope='row'>{escape(label)}</th>{cells}{payload_cells}</tr>")
    gaps = [evidence.gap] if evidence.gap else []
    if not any(item.kind == "model" and item.duration_ms is not None for item in evidence.intervals):
        gaps.append("No model response timing was retained.")
    if not any(item.kind == "tool" and item.duration_ms is not None for item in evidence.intervals):
        gaps.append("No completed tool timing was retained.")
    notes = "".join(f"<p>{escape(gap)}</p>" for gap in gaps)
    return f"""<section><h2>{escape(profile)}</h2>{notes}<div class="scroll"><table>
<thead><tr><th>Observation</th><th>Offset</th><th>Duration</th><th>Input tokens</th><th>Cached tokens</th><th>Output tokens</th><th>Call input</th><th>Call output</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>"""


def _failures(profile: str, directory: Path, run: Path) -> str:
    """Render error counts and link to the first local diagnostic in each group."""
    rows = []
    prefix = directory.relative_to(run)
    for group in collect_failures(directory):
        link = quote((prefix / group.path).as_posix())
        rows.append(f'<tr><td>{escape(group.tool)}</td><td>{escape(group.reason)}</td>'
                    f'<td class="number">{group.count}</td><td><a href="{link}#L{group.line}">'
                    f'Line {group.line}</a></td></tr>')
    table = ('<table><thead><tr><th>Tool</th><th>First error</th><th>Count</th><th>Evidence</th>'
             f'</tr></thead><tbody>{"".join(rows)}</tbody></table>') if rows else '<p>No failures in the retained logs.</p>'
    return f'<section><h3>{escape(profile)}</h3>{table}</section>'


def _format_number(value: object) -> str:
    """Format a saved number for a compact terminal report."""
    return "Unavailable" if value is None else f"{value:,}" if isinstance(value, int) else str(value)


def _failed_command_later_passed(directory: Path, path: str, line: int) -> bool:
    """Identify a failed command that was rerun successfully later in the same session."""
    artifact = directory / path
    try:
        lines = artifact.read_text(encoding="utf-8").splitlines()
        failed = json.loads(lines[line - 1]).get("item", {})
        command = failed.get("command")
        if not command:
            return False
        for entry in lines[line:]:
            item = json.loads(entry).get("item", {})
            if (item.get("type") == "command_execution" and item.get("command") == command
                    and item.get("exit_code") == 0):
                return True
        return False
    except (IndexError, OSError, ValueError, TypeError):
        return False


def _preflight_timings(directory: Path) -> list[tuple[str, str, float]]:
    """Read per-check durations when retained by the Foundation preflight."""
    checks = []
    for artifact in sorted(directory.glob("harbor/trial/*/agent/foundation-preflight.jsonl")):
        for line in artifact.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
                elapsed = event.get("elapsed_seconds")
                if isinstance(elapsed, (int, float)):
                    checks.append((str(event.get("check", "check")), str(event.get("status", "unknown")), elapsed))
            except (ValueError, AttributeError):
                continue
    return checks


def format_terminal_summary(output_dir: Path, run_id: str, task_id: str, control: str, variant: str) -> str:
    """Format saved paired metrics and actionable failure reasons for the terminal."""
    run = output_dir / run_id
    profiles = (control, variant)
    summaries = []
    failures_by_profile = []
    preflight_by_profile = []
    for profile in profiles:
        directory = run / profile / task_id
        result = BenchmarkResult.model_validate_json((directory / "result.json").read_bytes())
        try:
            timings = CodexTimings.model_validate_json((directory / TIMING_FILE).read_bytes())
        except FileNotFoundError:
            timings = CodexTimings()
        failures = collect_failures(directory)
        summary = _summary(result)
        model_calls = sum(item.kind == "model" for item in timings.intervals)
        outer_tool_calls = sum(item.kind == "tool" and item.layer == "outer" for item in timings.intervals)
        nested_tool_calls = sum(item.kind == "tool" and item.layer == "nested" for item in timings.intervals)
        summary["Model requests"] = _format_number(model_calls)
        summary["Outer tool calls"] = _format_number(outer_tool_calls)
        summary["Nested tool calls"] = _format_number(nested_tool_calls)
        summary["Tool failures"] = _format_number(sum(group.count for group in failures))
        input_tokens = result.usage_totals.input_tokens
        cached_tokens = result.usage_totals.cached_input_tokens
        summary["Uncached input"] = _format_number(input_tokens - cached_tokens
                                                   if input_tokens is not None and cached_tokens is not None else None)
        summary["Cached input share"] = (f"{cached_tokens / input_tokens:.1%}"
                                         if input_tokens and cached_tokens is not None else "Unavailable")
        summary["Average input / request"] = _format_number(round(input_tokens / model_calls)
                                                             if input_tokens is not None and model_calls else None)
        summaries.append(summary)
        failures_by_profile.append(failures)
        preflight_by_profile.append(_preflight_timings(directory))

    rows = [(label, summaries[0].get(label, "Unavailable"), summaries[1].get(label, "Unavailable"))
            for label in dict.fromkeys((*summaries[0], *summaries[1]))]
    widths = [max(len(row[column]) for row in [("Metric", control, variant), *rows]) for column in range(3)]
    table = [" | ".join(value.ljust(widths[index]) for index, value in enumerate(("Metric", control, variant))),
             "-+-".join("-" * width for width in widths)]
    table.extend(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)) for row in rows)
    output = [f"Benchmark comparison · {task_id} · {run_id}", *table, "",
              "Failures (expected red tests are marked when the same command later passes):"]
    for profile, failures in zip(profiles, failures_by_profile):
        if not failures:
            output.append(f"  {profile}: none")
            continue
        for group in failures:
            recovered = _failed_command_later_passed(run / profile / task_id, group.path, group.line)
            suffix = " (same command later passed)" if recovered else ""
            output.append(f"  {profile}: {group.tool} — {group.reason}{suffix} "
                          f"[{group.count}; {profile}/{task_id}/{group.path}:L{group.line}]")
    output.append("\nPreflight timings:")
    for profile, checks in zip(profiles, preflight_by_profile):
        if checks:
            for name, status, elapsed in checks:
                output.append(f"  {profile}: {name} — {status}, {elapsed:.3f} s")
        else:
            output.append(f"  {profile}: unavailable in this run's preflight artifact")
    output.append("Agent setup is the Harbor phase total; it can include startup work beyond these named checks.")
    return "\n".join(output)


def validate_project_url(project_url: str) -> None:
    """Require a credential-free private loopback Langfuse project URL."""
    project = urlsplit(project_url)
    if (project.scheme != "http" or project.hostname not in {"127.0.0.1", "localhost", "::1"} or project.username
            is not None or project.password or project.query or project.fragment or not project.path.startswith("/project/")):
        raise ValueError("Use the URL of the private loopback Langfuse project")


def save_comparison(output_dir: Path, run_id: str, task_id: str, control: str, variant: str, project_url: str) -> Path:
    """Join both profiles under one run and task and save a portable, credential-free report."""
    for identifier in (run_id, task_id, control, variant):
        _IDENTIFIER.validate_python(identifier)
    if variant == control:
        raise ValueError("Select two distinct profiles")
    validate_project_url(project_url)
    run = output_dir / run_id
    results = []
    timelines = []
    failures = []
    for profile in (control, variant):
        directory = run / profile / task_id
        result = BenchmarkResult.model_validate_json((directory / "result.json").read_bytes())
        if (result.run_id, result.task_id, result.configuration_id) != (run_id, task_id, profile):
            raise ValueError(f"Result identity mismatch for {profile}")
        if results and results[0].trace_id == result.trace_id:
            raise ValueError("Profiles must have distinct trace identifiers")
        results.append(result)
        try:
            timings = CodexTimings.model_validate_json((directory / TIMING_FILE).read_bytes())
        except FileNotFoundError:
            timings = CodexTimings(gap="Timing evidence unavailable for this bundle.")
        timelines.append(_timeline(profile, timings))
        failures.append(_failures(profile, directory, run))

    first, second = map(_summary, results)
    rows = "".join(f"<tr><th scope='row'>{escape(label)}</th>"
                   f"<td>{first.get(label, 'Unavailable')}</td><td>{second.get(label, 'Unavailable')}</td></tr>"
                   for label in dict.fromkeys((*first, *second)))
    headers = "".join(f'<th scope="col">{escape(r.configuration_id)} · '
                      f'<a href="{escape(project_url.rstrip("/"))}/traces/{r.trace_id}">Open Langfuse trace</a></th>'
                      for r in results)
    report = run / f"{task_id}-{control}-vs-{variant}.html"
    report.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(task_id)} benchmark comparison</title>
<style>{_STYLE}</style><main><h1>{escape(task_id)} benchmark comparison</h1><p>Run {escape(run_id)}</p>
<table><thead><tr><th>Measurement</th>{headers}</tr></thead><tbody>{rows}</tbody></table>
<h2>Model and tool timings</h2><p>Offsets start at each profile’s first observation. Model durations estimate elapsed
time between recorded Codex events and can include orchestration and tool execution. Provider inference time is unavailable.
Timing rows can overlap. Cached input is included in input totals.</p><div class="pair">{''.join(timelines)}</div>
<h2>Tool and setup failures</h2><div class="pair">{''.join(failures)}</div></main></html>
""", encoding="utf-8")
    print(format_terminal_summary(output_dir, run_id, task_id, control, variant), file=sys.stderr)
    return report


def main() -> None:
    """Accept the saved run identity and print the resulting report path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--control", default="baseline")
    parser.add_argument("--variant", default="foundation")
    parser.add_argument("--project-url", required=True)
    args = parser.parse_args()
    try:
        print(save_comparison(args.output_dir, args.run_id, args.task, args.control, args.variant, args.project_url))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
