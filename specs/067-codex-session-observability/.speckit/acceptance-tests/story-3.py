"""Verify a fresh Harbor pair, its saved comparison, and stable private project totals."""

import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit

import pytest

from benchmark_execution.codex_timings import TIMING_FILE, CodexTimings, collect_codex_timings
from benchmark_execution.langfuse_export import LangfuseSettings, export_result
from benchmark_execution.models import BenchmarkResult

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = ROOT / ".speckit/runtime/implement/067/benchmark-runs"
RUN = "067-2d9fe2ab7bd444f2a76ba29f9a2010aa"
TASK = "price-total"
PROFILES = ("baseline", "foundation")
REPORT = OUTPUT / RUN / f"{TASK}-baseline-vs-foundation.html"
PROJECT = "http://127.0.0.1:3000/project/codex-sessions"
_live = run_path(str(ROOT / "tests/integration/benchmark_execution/test_langfuse_live.py"))


def _settings() -> LangfuseSettings:
    """Read private project credentials from the ignored local Compose configuration."""
    path = ROOT / "config/langfuse/.env.local"
    values = dict(line.split("=", 1) for line in path.read_text().splitlines()
                  if "=" in line and not line.startswith("#"))
    return LangfuseSettings.from_environment({
        "LANGFUSE_BASE_URL": "http://127.0.0.1:3000",
        "LANGFUSE_PRIVATE_BASE_URL": "http://127.0.0.1:3000",
        "LANGFUSE_PUBLIC_KEY": values["LANGFUSE_INIT_PROJECT_PUBLIC_KEY"],
        "LANGFUSE_SECRET_KEY": values["LANGFUSE_INIT_PROJECT_SECRET_KEY"],
    })


def _observations(settings: LangfuseSettings, **params: str) -> list[dict]:
    """Use the production API to read timestamped observations and billing fields."""
    return _live["_query"](settings, _live["_OBSERVATIONS"], fields=_live["_OBSERVATION_FIELDS"] + ",io",
                           limit="100", **params)


def test_saved_benchmark_comparison_and_live_traces() -> None:
    """Match local Harbor and comparison evidence to Langfuse time, usage, and verifier scores."""
    settings = _settings()
    results = []
    contents = REPORT.read_text(encoding="utf-8")
    assert 'class="pair"' in contents and "Provider inference time is unavailable" in contents
    for profile in PROFILES:
        directory = OUTPUT / RUN / profile / TASK
        result = BenchmarkResult.model_validate_json((directory / "result.json").read_bytes())
        results.append(result)
        harbor_file, = (directory / "harbor/trial").glob("*/result.json")
        rewards = json.loads(harbor_file.read_text())["verifier_result"]["rewards"]
        assert result.verifier_result.rewards == rewards == {"reward": 1}
        assert f'{PROJECT}/traces/{result.trace_id}"' in contents

        saved = CodexTimings.model_validate_json((directory / TIMING_FILE).read_bytes())
        timings = collect_codex_timings(directory)
        assert timings.model_dump() == saved.model_dump() and not timings.gap
        remote = _observations(settings, traceId=result.trace_id)
        root, = (item for item in remote if item["name"] == "benchmark.task")
        turn, = timings.turns
        assert json.loads(root["input"]) == turn.input and json.loads(root["output"]) == turn.output
        assert turn.input and turn.output
        tool_rows = [item for item in remote if item["metadata"].get("timing_source") == "codex_rollout"]
        assert any(item["input"] and item["output"] for item in tool_rows)
        for item in tool_rows:
            started_ms = round(datetime.fromisoformat(item["startTime"]).timestamp() * 1000)
            local, = (interval for interval in timings.intervals
                      if interval.kind == "tool" and interval.name == item["name"] and interval.start_ms == started_ms)
            for field_name in ("input", "output"):
                if (value := getattr(local, field_name)) is not None:
                    assert json.loads(item[field_name]) == value
        for kind in ("model", "tool"):
            expected = Counter((item.name, item.duration_ms) for item in timings.intervals
                               if item.kind == kind and item.duration_ms is not None)
            assert expected, f"{profile} lacks {kind} timing"
            seen = Counter((item["name"].removeprefix("model: ") if kind == "model" else item["name"],
                            round(_live["_elapsed"](item) * 1000)) for item in remote
                           if item["metadata"].get("timing_source") == (
                               "codex_rollout_estimate" if kind == "model" else "codex_rollout"))
            assert seen == expected
        responses = [item.tokens for item in timings.intervals if item.tokens is not None]
        assert sum(tokens.input_tokens for tokens in responses) == result.usage_totals.input_tokens
        assert sum(tokens.cached_input_tokens for tokens in responses) == result.usage_totals.cached_input_tokens
        assert sum(tokens.output_tokens for tokens in responses) == result.usage_totals.output_tokens
    _live["_assert_comparison"](settings, OUTPUT, RUN, TASK, results)


def test_profile_filters_and_replay_preserve_counts() -> None:
    """Read private origin and profile filters, then replay the saved pair without adding counted data."""
    settings = _settings()
    before = _observations(settings, sessionId=RUN)
    roots = [item for item in before if item["name"] == "benchmark.task"]
    assert {item["metadata"]["configuration_id"] for item in roots} == set(PROFILES)
    assert all(item["environment"] == "harbor-benchmark" for item in before)
    assert urlsplit(PROJECT).netloc == settings.endpoint.netloc
    scores = {trace: _live["_query"](settings, _live["_SCORES"], traceId=trace)
              for trace in (item["traceId"] for item in roots)}
    for item in roots:
        profile = item["metadata"]["configuration_id"]
        directory = OUTPUT / RUN / profile / TASK
        result = BenchmarkResult.model_validate_json((directory / "result.json").read_bytes())
        start = datetime.fromisoformat(item["startTime"])
        timings = collect_codex_timings(directory)
        model = next(row["model"] for row in before if row["traceId"] == item["traceId"] and row["type"] == "GENERATION")
        export_result(settings, result, item["id"], round(start.timestamp() * 1000) * 1_000_000, model,
                      timings=timings, receipt_dir=directory)

    deadline = time.monotonic() + 30
    for profile in PROFILES:
        filters = [
            {"type": "string", "column": "sessionId", "operator": "=", "value": RUN},
            {"type": "string", "column": "environment", "operator": "=", "value": "harbor-benchmark"},
            {"type": "arrayOptions", "column": "tags", "operator": "any of", "value": [f"benchmark-profile:{profile}"]},
        ]
        expected = Counter(item["id"] for item in before if item["metadata"]["configuration_id"] == profile)
        while True:
            after = _observations(settings, filter=json.dumps(filters))
            if Counter(item["id"] for item in after) == expected:
                break
            if time.monotonic() >= deadline:
                pytest.fail(f"Missing or duplicated observations after replay for {profile}")
            time.sleep(1)
        assert all(item["metadata"]["configuration_id"] == profile for item in after)
    assert Counter(item["id"] for item in _observations(settings, sessionId=RUN)) == Counter(item["id"] for item in before)
    for trace, original in scores.items():
        current = _live["_query"](settings, _live["_SCORES"], traceId=trace)
        assert Counter((item["id"], item["value"]) for item in current) == Counter(
            (item["id"], item["value"]) for item in original)
