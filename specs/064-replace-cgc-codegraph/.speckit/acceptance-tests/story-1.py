"""Verify current native structural answers without manual refresh."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
LIVE = runpy.run_path(str(ROOT / "tests/integration/test_native_codegraph.py"))
CONTRACT = runpy.run_path(str(ROOT / "tests/unit/test_read_code_native.py"))
codegraph_project = LIVE["codegraph_project"]
test_open_session = LIVE["test_native_mcp_reports_pending_paths_and_updates_the_graph"]
test_disconnected_edit = LIVE["test_native_mcp_reconciles_disconnected_edits_on_first_query"]
test_native_reader = LIVE["test_read_code_routes_structural_queries_to_native_mcp"]
test_error_guidance = CONTRACT["test_error_guidance_and_version_text"]
test_missing_binary = CONTRACT["test_missing_binary_reports_direct_read_fallback"]


@pytest.fixture(autouse=True)
def require_pinned_codegraph() -> None:
    """Require the live backend for acceptance."""
    assert (ROOT / "node_modules/.bin/codegraph").is_file(), "Run npm ci before story 1 acceptance."
