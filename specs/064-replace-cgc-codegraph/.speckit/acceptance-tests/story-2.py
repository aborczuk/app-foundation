"""Verify that common workflows and retained caches need no CGC lifecycle."""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LIVE = runpy.run_path(str(ROOT / "tests/integration/test_live_edit_validation_consolidation.py"))
LOCK = runpy.run_path(str(ROOT / "tests/unit/test_cgc_index_lifecycle.py"))
EVIDENCE = runpy.run_path(str(ROOT / "tests/unit/test_workflow_evidence.py"))
REGISTRATION = runpy.run_path(str(ROOT / "tests/unit/test_native_codegraph_registration.py"))

test_bootstrap = LIVE["test_live_bootstrap_session_without_structural_runtime"]
test_edit_and_commit = LIVE["test_live_inconsistent_multi_file_edit_edit_code_evidence_and_git_hook_fallback"]
test_lock = LOCK["test_python_lock_keeps_discovery_dependencies_without_cgc"]
test_caches = EVIDENCE["test_repo_local_tool_env_isolates_home_and_xdg_inside_repo"]
test_codex = REGISTRATION["test_codex_launches_pinned_native_codegraph_for_the_checkout"]
test_claude = REGISTRATION["test_claude_uses_the_same_native_codegraph_launch"]
