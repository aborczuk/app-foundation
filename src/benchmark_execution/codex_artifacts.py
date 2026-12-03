"""Locate retained Codex rollout transcripts in a benchmark task bundle."""

from pathlib import Path


def find_codex_rollouts(directory: Path) -> tuple[Path, ...]:
    """Return retained Codex transcripts without depending on Harbor's layout."""
    return tuple(sorted(directory.rglob("rollout-*.jsonl")))
