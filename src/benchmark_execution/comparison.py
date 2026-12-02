"""Save a side-by-side HTML comparison from two persisted Harbor result bundles."""

import argparse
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
        label = f"Model · {item.name}" if item.kind == "model" else f"Tool · {item.name}"
        rows.append(f"<tr><th scope='row'>{escape(label)}</th>{cells}</tr>")
    gaps = [evidence.gap] if evidence.gap else []
    if not any(item.kind == "model" and item.duration_ms is not None for item in evidence.intervals):
        gaps.append("No model response timing was retained.")
    if not any(item.kind == "tool" and item.duration_ms is not None for item in evidence.intervals):
        gaps.append("No completed tool timing was retained.")
    notes = "".join(f"<p>{escape(gap)}</p>" for gap in gaps)
    return f"""<section><h2>{escape(profile)}</h2>{notes}<div class="scroll"><table>
<thead><tr><th>Observation</th><th>Offset</th><th>Duration</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead>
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
