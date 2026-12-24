from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from workflow_certify import certify_stage
from workflow_certify_check import certification_report
from workflow_complete import complete_workflow, completion_preflight
from workflow_lib import current_commit, validate_state

FULL_CONTEXT = """# Demo

## Authority / ownership
repo
## Inputs
dep.txt
## Objective
test
## In Scope
test
## Out of Scope
none
## Dependencies
dep.txt
## Process
test
## Outputs
result
## Acceptance
pass
## Verify
unit tests
## Protected State
main unchanged
## Known closed decisions
none
## Stop Conditions
validation failure
"""

REPORT = """# Completion Report

status: complete
validation_result: PASS
protected_state: PASS
handoff_updated: YES

## Workflow / Stage
demo/A
## Working location
repo / branch
## Provenance
commits recorded
## State changed
implementation complete
## Files / outputs
result.txt
## Evidence
unit tests pass
## Validation
- unit tests: PASS
## Protected state
unchanged
## Stale / uncertain state
none
## Blockers
none
## Closed decisions
none
## Handoff update
- HANDOFF.md updated: YES
## Next action
complete workflow
"""


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def make_repo(*, pinned: bool = True) -> tuple[tempfile.TemporaryDirectory, Path]:
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "workflow/active/demo/output").mkdir(parents=True)
    for name in ["AGENTS.md", "CONTEXT.md", "HANDOFF.md"]:
        (root / name).write_text(f"# {name}\n")
    (root / "dep.txt").write_text("one\n")
    (root / "workflow/active/demo/CONTEXT.md").write_text(FULL_CONTEXT)
    git(root, "add", ".")
    git(root, "commit", "-qm", "start")
    started = current_commit(root)
    dep_blob = git(root, "hash-object", "dep.txt") if pinned else None
    (root / "workflow/active/demo/output/result.txt").write_text("result\n")
    (root / "workflow/active/demo/output/completion-report.md").write_text(REPORT)
    state = {
        "schema_version": 1,
        "workflow_id": "demo",
        "title": "demo",
        "status": "active",
        "active_stage": "A",
        "provenance": {"started_from_commit": started, "validated_commit": None},
        "execution": {"mode": "implementation", "branch": "main", "worktree": str(root), "owner": "coordinator", "write_paths": ["*"]},
        "stages": [{
            "id": "A",
            "status": "active",
            "context": "workflow/active/demo/CONTEXT.md",
            "depends_on_stages": [],
            "depends_on": [{"path": "dep.txt", "blob": dep_blob}],
            "outputs": ["workflow/active/demo/output/result.txt"],
            "completion_report": "workflow/active/demo/output/completion-report.md",
        }],
    }
    (root / "workflow/active/demo/state.json").write_text(json.dumps(state, indent=2) + "\n")
    (root / "workflow/index.json").write_text(json.dumps({"schema_version": 1, "primary": "demo"}) + "\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "candidate")
    return temp, root


class CertificationLifecycleTests(unittest.TestCase):
    def test_certification_gate_passes_clean_complete_stage(self):
        temp, root = make_repo()
        try:
            report = certification_report(root, "demo")
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["candidate_commit"], current_commit(root))
        finally:
            temp.cleanup()

    def test_certification_gate_rejects_unpinned_dependency(self):
        temp, root = make_repo(pinned=False)
        try:
            errors = certification_report(root, "demo")["errors"]
            self.assertTrue(any("unpinned" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_certification_gate_rejects_dirty_tree(self):
        temp, root = make_repo()
        try:
            (root / "dirty.txt").write_text("dirty")
            errors = certification_report(root, "demo")["errors"]
            self.assertTrue(any("clean" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_certify_then_complete_archives_atomically(self):
        temp, root = make_repo()
        try:
            candidate = current_commit(root)
            certify_stage(root, "demo", write=True)
            state = json.loads((root / "workflow/active/demo/state.json").read_text())
            self.assertEqual(state["status"], "certified")
            self.assertEqual(state["provenance"]["validated_commit"], candidate)
            git(root, "add", ".")
            git(root, "commit", "-qm", "certification record")
            self.assertEqual(completion_preflight(root, "demo")["errors"], [])
            result = complete_workflow(root, "demo", write=True)
            self.assertTrue(result["write"])
            self.assertFalse((root / "workflow/active/demo").exists())
            completed = root / "workflow/completed/demo/state.json"
            self.assertTrue(completed.is_file())
            archived = json.loads(completed.read_text())
            self.assertEqual(archived["status"], "completed")
            self.assertTrue(archived["stages"][0]["context"].startswith("workflow/completed/demo/"))
            self.assertEqual(validate_state(root, completed, historical=True), [])
            index = json.loads((root / "workflow/index.json").read_text())
            self.assertIsNone(index["primary"])
        finally:
            temp.cleanup()

    def test_completion_rejects_uncertified_workflow(self):
        temp, root = make_repo()
        try:
            errors = completion_preflight(root, "demo")["errors"]
            self.assertTrue(any("must be certified" in error for error in errors))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
