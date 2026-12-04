"""Smoke tests for the speckit end-to-end governance doc."""

from __future__ import annotations

from pathlib import Path


def test_end_to_end_doc_marks_implement_as_command_agent_owned_generative() -> None:
    """Keep governance docs aligned to the implement orchestration boundary."""
    doc_path = Path(__file__).resolve().parents[2] / "docs" / "governance" / "speckit-end-to-end.md"
    doc_text = doc_path.read_text(encoding="utf-8")

    assert "`/speckit.implement` is a generative command-agent-owned orchestration step." in doc_text
    assert "The manifest routes `speckit.implement` to the current command agent. The agent implements tasks in order and reuses one QA subagent to review complete stories." in doc_text
    assert "It is not a deterministic step-script runner and it must not delegate task execution to a Codex subrunner." in doc_text
    assert "agent-owned Composio follow-through happens after canonical repo closeout" in doc_text
