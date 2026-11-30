from __future__ import annotations

from pathlib import Path

from scripts import hook_edit_paths


def test_collect_changed_paths_keeps_new_repo_local_targets() -> None:
    """The shared helper should keep new repo-local targets even before they exist."""
    root = Path(__file__).resolve().parents[2]
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "file_path": "specs/999-example/spec.md",
            "content": "# Example\n",
        },
    }

    changed_paths = hook_edit_paths.collect_changed_paths(payload, root=root)

    assert changed_paths == [root / "specs/999-example/spec.md"]


def test_direct_edit_branch_guard_paths_exempts_specs_and_governance_markdown() -> None:
    """The shared helper should exempt all specs paths and governance Markdown only."""
    root = Path(__file__).resolve().parents[2]
    exempt_paths = [
        root / "specs/999-example/spec.md",
        root / "specs/999-example/metrics.json",
        root / "docs/governance/example.md",
    ]
    guarded_paths = [
        root / "docs/notes/example.md",
        root / "docs/governance/example.json",
        root / "specs-old/example.json",
        root / "src/example.py",
    ]

    assert hook_edit_paths.direct_edit_branch_guard_paths(exempt_paths, root=root) == []
    assert hook_edit_paths.direct_edit_branch_guard_paths(guarded_paths, root=root) == guarded_paths


def test_deleted_spec_paths_remain_branch_exempt() -> None:
    """Deleted spec artifacts should remain exempt after patch-path normalization."""
    root = Path(__file__).resolve().parents[2]
    payload = {
        "tool_name": "apply_patch",
        "tool_input": {
            "patch": (
                "*** Begin Patch\n"
                "*** Delete File: specs/999-example/metrics.json\n"
                "*** End Patch\n"
            )
        },
    }

    changed_paths = hook_edit_paths.collect_changed_paths(payload, root=root)

    assert changed_paths == [root / "specs/999-example"]
    assert hook_edit_paths.direct_edit_branch_guard_paths(changed_paths, root=root) == []
