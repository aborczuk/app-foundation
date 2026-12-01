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


def test_deleted_spec_paths_are_normalized() -> None:
    """Deleted spec artifacts resolve to their parent directory."""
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
