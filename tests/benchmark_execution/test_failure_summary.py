"""Check that saved logs provide compact first-error evidence without raw tool output."""

import json
from pathlib import Path

from benchmark_execution.failure_summary import collect_failures


def test_saved_failures_group_retries_and_link_to_first_evidence(tmp_path: Path) -> None:
    """Group retries, count denials separately, and keep credentials out of the summary."""
    agent = tmp_path / "harbor/trial/trial-a/agent"
    agent.mkdir(parents=True)
    log = agent / "codex.txt"
    commands = [
        (4, "pytest_guard.py run -- tests", "summary: rootdir: /app"),
        (0, "pytest_guard.py show --latest --full", "pytest: error: unrecognized arguments: --reruns=3 secret=x"),
        (4, "pytest_guard.py run -- tests", "pytest: error: unrecognized arguments: --reruns=3 secret=y"),
    ]
    log.write_text("unparseable\n" + "\n".join(json.dumps({"type": "item.completed", "item": {
        "type": "command_execution", "command": command, "exit_code": code, "aggregated_output": output,
    }}) for code, command, output in commands), encoding="utf-8")
    session = agent / "sessions/rollout-fixture.jsonl"
    session.parent.mkdir()
    session.write_text(json.dumps({"type": "response_item", "payload": {
        "type": "custom_tool_call_output", "output": [{"text": "Script error:\nCommand blocked by PreToolUse hook: Direct git diff calls are denied. secret=z"}],
    }}), encoding="utf-8")

    retries, denial = collect_failures(tmp_path)

    assert retries.count == 2
    assert retries.reason == "Pytest rejected --reruns"
    assert retries.line == 3
    assert retries.path == log.relative_to(tmp_path).as_posix()
    assert denial.count == 1
    assert denial.reason == "Hook required the bounded diff wrapper"
    assert "secret=" not in repr((retries, denial))
