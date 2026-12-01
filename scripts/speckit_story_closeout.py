"""Review a story once and sync its task closeouts as one edit unit."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import offline_qa
import speckit_closeout_task
import speckit_implement_docs
import task_ledger
from speckit_build_offline_qa_payload import DEFAULT_QUALITY_GUARDS, _task_context
from speckit_implement_contract import build_payload_run_id, compute_payload_digest, utc_now_iso
from speckit_implement_gate import _run_story_acceptance


def _changed_paths(repo_root: Path) -> list[str]:
    """List changed tracked and untracked files, including the two sides of a rename."""
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", "HEAD", "--"], cwd=repo_root,
    )
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=repo_root,
    )
    return sorted(set((changed + untracked).decode().split("\0")) - {""})


def _runtime_dir(repo_root: Path, feature_id: str) -> Path:
    """Return the ignored runtime location for story evidence and sync recovery."""
    if not task_ledger.FEATURE_ID_RE.fullmatch(feature_id):
        raise ValueError("invalid_story_feature_id")
    return repo_root / ".speckit" / "runtime" / "implement" / feature_id


def _active_story(repo_root: Path, feature_dir: Path, feature_id: str, story_id: int, actor: str) -> list[str]:
    """Resolve the reserved story tasks from the task ledger and their document order."""
    state = task_ledger.feature_state_for(repo_root / ".speckit" / "task-ledger.jsonl", feature_id)
    expected_prefix = f"story-review:US{story_id}:"
    tasks = [
        definition.task_id for definition in task_ledger.parse_task_definitions(feature_dir / "tasks.md")
        if (current := state.tasks.get(definition.task_id)) is not None and not current.closed
        and current.owner_actor == actor and (current.story_scope or "").startswith(expected_prefix)
    ]
    if not tasks:
        raise ValueError(f"story_not_reserved:US{story_id}")
    return tasks


def review_story(
    repo_root: Path, feature_dir: Path, *, feature_id: str, story_id: int, actor: str, attempt: int,
) -> dict[str, Any]:
    """Collect real test evidence and run offline QA once for the reserved story."""
    task_ids = _active_story(repo_root, feature_dir, feature_id, story_id, actor)
    task_id = task_ids[0]
    criteria = dict.fromkeys(
        criterion for member in task_ids for criterion in _task_context(feature_dir / "tasks.md", member)[1]
    )
    paths = _changed_paths(repo_root)
    acceptance = _run_story_acceptance(repo_root, feature_dir, story_id=story_id)
    suite = feature_dir.relative_to(repo_root) / ".speckit" / "acceptance-tests" / f"story-{story_id}.py"
    payload = {
        "feature_id": feature_id,
        "task_id": task_id,
        "story_tasks": task_ids,
        "attempt": attempt,
        "payload_generated_at": utc_now_iso(),
        "payload_run_id": build_payload_run_id(task_id, attempt),
        "diff": "\n".join(paths),
        "acceptance_criteria": list(criteria),
        "quality_guards": list(DEFAULT_QUALITY_GUARDS),
        "changed_files": paths,
        "test_runs": [{
            "command": f"python scripts/pytest_guard.py run -- {suite}",
            "exit_code": 0 if acceptance["ok"] else 1,
            "output": json.dumps(acceptance, sort_keys=True),
        }],
    }
    payload["payload_digest"] = compute_payload_digest(payload)
    runtime = _runtime_dir(repo_root, feature_id)
    payload_file = runtime / f"{payload['payload_run_id']}.payload.json"
    offline_qa.write_result(payload_file, payload)
    result = offline_qa.build_result(payload, offline_qa.run_behavioral_qa(payload_file))
    result.update(story_id=story_id, story_tasks=task_ids, suite=str(suite), story_acceptance=acceptance)
    if not acceptance["ok"]:
        result["verdict"] = offline_qa.VERDICT_FIX_REQUIRED
        result["findings"].append("Story acceptance did not pass.")
    result_file = runtime / f"{result['qa_run_id']}.result.json"
    offline_qa.write_result(result_file, result)
    return {
        "ok": result["verdict"] == offline_qa.VERDICT_PASS,
        "result_file": str(result_file),
        "qa_run_id": result["qa_run_id"],
        "result_verdict": result["verdict"],
        "findings": result["findings"],
        "story_acceptance": acceptance,
    }


def finish_story(
    repo_root: Path, feature_dir: Path, *, feature_id: str, actor: str,
    result_path: Path | None = None, timeout_seconds: int = 300,
) -> dict[str, Any] | None:
    """Close each reviewed task and sync once, resuming a pending sync before new work."""
    pending_path = _runtime_dir(repo_root, feature_id) / "pending-story.json"
    head = None
    if pending_path.is_file():
        pending = json.loads(pending_path.read_text(encoding="utf-8"))
        if pending["actor"] != actor:
            raise ValueError("pending_story_owned_elsewhere")
        result_path = Path(pending["result_file"])
    elif result_path is None:
        return None
    else:
        pending = None
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=repo_root, text=True).strip()
    if branch != feature_dir.name:
        raise ValueError("story_sync_requires_feature_branch")
    report = json.loads(result_path.read_text(encoding="utf-8"))
    if report["feature_id"] != feature_id or report["verdict"] != offline_qa.VERDICT_PASS:
        raise ValueError("story_qa_pass_required")

    story_id = report["story_id"]
    tasks_file = feature_dir / "tasks.md"
    ledger_path = repo_root / ".speckit" / "task-ledger.jsonl"
    paths = set(report["changed_files_considered"]) | {
        str(path.relative_to(repo_root)) for path in (tasks_file, ledger_path, feature_dir / "quickstart.md")
    }
    actual_paths = set(_changed_paths(repo_root))
    if actual_paths - paths:
        raise ValueError("story_sync_has_unreviewed_paths:" + ",".join(sorted(actual_paths - paths)))
    if pending is None:
        if report["story_tasks"] != _active_story(repo_root, feature_dir, feature_id, story_id, actor):
            raise ValueError("story_qa_scope_changed")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_root, text=True).strip()
        pending_path.parent.mkdir(parents=True, exist_ok=True)
        staged = pending_path.with_suffix(".tmp")
        pending = {"result_file": str(result_path.resolve()), "actor": actor, "base": head}
        offline_qa.write_result(staged, pending)
        staged.replace(pending_path)

    closed_tasks = []
    for task_id in report["story_tasks"]:
        closed = speckit_closeout_task.closeout_task(
            feature_id=feature_id, task_id=task_id, tasks_file=tasks_file, ledger_file=ledger_path,
            commit_sha=None, qa_run_id=report["qa_run_id"], qa_result_path=result_path, actor=actor,
        )
        if not closed.ok:
            raise ValueError(f"story_task_closeout_failed:{task_id}")
        closed_tasks.append(json.loads(closed.to_json()))
    speckit_implement_docs.apply_update(speckit_implement_docs.UpdateRequest(
        feature_dir=feature_dir,
        entry_id=f"US{story_id}-{report['task_id']}",
        runbook_notes=(f"Run `python scripts/pytest_guard.py run -- {report['suite']}` to verify US{story_id}.",),
        decision_log_entries=(
            f"Closed {', '.join(report['story_tasks'])} using shared QA result {report['qa_run_id']}.",
        ),
    ))
    commit_message = f"Implement {feature_id} user story {story_id}"
    log_path = pending_path.with_name(f"story-{story_id}.sync.log")
    head = head or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_root, text=True).strip()
    if head == pending["base"]:
        run = subprocess.run(
            [sys.executable, str(repo_root / "scripts" / "edit_code.py"), "sync", "--no-push",
             "--paths", *sorted(paths), "--tests", report["suite"], "--commit-message", commit_message],
            cwd=repo_root, capture_output=True, text=True, timeout=timeout_seconds, check=False,
        )
        log_path.write_text(run.stdout + run.stderr, encoding="utf-8")
        if run.returncode != 0:
            raise ValueError(f"story_sync_failed:US{story_id}:{log_path}")
    parent, subject = subprocess.check_output(
        ["git", "show", "-s", "--format=%P%n%s", "HEAD"], cwd=repo_root, text=True,
    ).rstrip("\n").split("\n", 1)
    if parent != pending["base"] or subject != commit_message or _changed_paths(repo_root):
        raise ValueError(f"story_sync_commit_mismatch:US{story_id}:{log_path}")
    push = subprocess.run(
        ["git", "push", "--set-upstream", "origin", f"HEAD:refs/heads/{feature_dir.name}"],
        cwd=repo_root, capture_output=True, text=True, timeout=timeout_seconds, check=False,
    )
    with log_path.open("a", encoding="utf-8") as log:
        log.write(push.stdout + push.stderr)
    if push.returncode != 0:
        raise ValueError(f"story_push_failed:US{story_id}:{log_path}")
    pending_path.unlink()
    return {"ok": True, "story_id": story_id, "tasks": closed_tasks, "sync_log": str(log_path)}


def main() -> int:
    """Expose the shared story lifecycle to the direct implementation command."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("reserve", "review", "close"))
    parser.add_argument("--feature-dir", required=True, type=Path)
    parser.add_argument("--actor", default="codex")
    parser.add_argument("--story-id", type=int)
    parser.add_argument("--attempt", default=1, type=int)
    parser.add_argument("--result-file", type=Path)
    args = parser.parse_args()
    repo_root = Path.cwd().resolve()
    feature_dir = args.feature_dir.resolve()
    feature_id = feature_dir.name.split("-", 1)[0]
    try:
        if args.action == "reserve":
            from speckit_implement_step import _select_next_registered_task

            recovery = finish_story(repo_root, feature_dir, feature_id=feature_id, actor=args.actor)
            queue = _select_next_registered_task(
                repo_root=repo_root, feature_dir=feature_dir, feature_id=feature_id,
                actor=args.actor, correlation_id=f"direct:{feature_id}",
            )
            result = {"ok": True, "scope": queue, "recovered_story": recovery}
        elif args.action == "review":
            if args.story_id is None:
                raise ValueError("story_id_required")
            result = review_story(
                repo_root, feature_dir, feature_id=feature_id, story_id=args.story_id,
                actor=args.actor, attempt=args.attempt,
            )
        else:
            result = finish_story(
                repo_root, feature_dir, feature_id=feature_id, actor=args.actor, result_path=args.result_file,
            ) or {"ok": False, "reason": "story_result_required"}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result = {"ok": False, "reason": str(exc)}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
