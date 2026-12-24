from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from workflow_activate import activate_workflow
from workflow_lib import current_commit, validate_state
from workflow_new import create_workflow
from workflow_pin import pin_workflow
from workflow_reopen import reopen_stage
from workflow_selection import active_workflows, validate_index

FULL_CONTEXT = """# Demo

## Authority / ownership
repo
## Inputs
none
## Objective
test
## In Scope
test
## Out of Scope
none
## Dependencies
none
## Process
test
## Outputs
none
## Acceptance
pass
## Verify
test
## Protected State
none
## Known closed decisions
none
## Stop Conditions
none
"""


def init_repo() -> tuple[tempfile.TemporaryDirectory, Path]:
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
    (root / "templates/icm").mkdir(parents=True)
    (root / "workflow/active").mkdir(parents=True)
    source_root = Path(__file__).resolve().parents[1]
    (root / "templates/icm/STAGE-CONTEXT.md").write_text((source_root / "templates/icm/STAGE-CONTEXT.md").read_text())
    (root / "templates/icm/STATE.json").write_text((source_root / "templates/icm/STATE.json").read_text())
    for name in ["AGENTS.md", "CONTEXT.md", "HANDOFF.md"]:
        (root / name).write_text(f"# {name}\n")
    (root / "dep.txt").write_text("one\n")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial"], check=True)
    return temp, root


def execution(root: Path, mode: str = "implementation") -> dict:
    return {"mode": mode, "branch": "main", "worktree": str(root), "owner": "coordinator", "write_paths": [] if mode == "read-only-audit" else ["*"]}


class CoreHardeningTests(unittest.TestCase):
    def test_new_workflow_records_provenance_and_starts_blocked(self):
        temp, root = init_repo()
        try:
            result = create_workflow(root, "demo")
            state = json.loads((root / result["path"] / "state.json").read_text())
            self.assertEqual(state["provenance"]["started_from_commit"], current_commit(root))
            self.assertEqual(state["status"], "blocked")
            self.assertEqual(state["stages"][0]["status"], "blocked")
            self.assertEqual(state["stages"][0]["block_reason"], "contract_incomplete")
        finally:
            temp.cleanup()

    def test_activation_rejects_placeholders_then_accepts_complete_contract(self):
        temp, root = init_repo()
        try:
            create_workflow(root, "demo")
            with self.assertRaises(ValueError):
                activate_workflow(root, "demo", write=False)
            (root / "workflow/active/demo/CONTEXT.md").write_text(FULL_CONTEXT)
            activate_workflow(root, "demo", write=True)
            state = json.loads((root / "workflow/active/demo/state.json").read_text())
            self.assertEqual(state["status"], "active")
            self.assertEqual(state["stages"][0]["status"], "active")
        finally:
            temp.cleanup()

    def test_certified_stage_cannot_be_re_pinned(self):
        temp, root = init_repo()
        try:
            folder = root / "workflow/active/demo"
            folder.mkdir(parents=True)
            (folder / "CONTEXT.md").write_text(FULL_CONTEXT)
            old_blob = subprocess.run(["git", "-C", str(root), "hash-object", "dep.txt"], check=True, capture_output=True, text=True).stdout.strip()
            state = {"schema_version": 1, "workflow_id": "demo", "title": "demo", "status": "active", "active_stage": "A", "provenance": {"started_from_commit": current_commit(root), "validated_commit": current_commit(root)}, "execution": execution(root), "stages": [{"id": "A", "status": "certified", "context": "workflow/active/demo/CONTEXT.md", "depends_on_stages": [], "depends_on": [{"path": "dep.txt", "blob": old_blob}], "outputs": []}]}
            (folder / "state.json").write_text(json.dumps(state))
            (root / "workflow/index.json").write_text(json.dumps({"schema_version": 1, "primary": "demo"}))
            (root / "dep.txt").write_text("two\n")
            dry = pin_workflow(root, "demo", write=False)
            self.assertTrue(dry["changes"][0]["locked"])
            with self.assertRaisesRegex(ValueError, "reopen/invalidate"):
                pin_workflow(root, "demo", write=True)
        finally:
            temp.cleanup()

    def test_reopen_invalidates_downstream_and_allows_repin(self):
        temp, root = init_repo()
        try:
            folder = root / "workflow/active/demo"
            folder.mkdir(parents=True)
            (folder / "CONTEXT.md").write_text(FULL_CONTEXT)
            old_blob = subprocess.run(["git", "-C", str(root), "hash-object", "dep.txt"], check=True, capture_output=True, text=True).stdout.strip()
            state = {"schema_version": 1, "workflow_id": "demo", "title": "demo", "status": "active", "active_stage": "B", "provenance": {"started_from_commit": current_commit(root), "validated_commit": current_commit(root)}, "execution": execution(root), "stages": [
                {"id": "A", "status": "certified", "context": "workflow/active/demo/CONTEXT.md", "depends_on_stages": [], "depends_on": [{"path": "dep.txt", "blob": old_blob}], "outputs": []},
                {"id": "B", "status": "active", "context": "workflow/active/demo/CONTEXT.md", "depends_on_stages": ["A"], "depends_on": [], "outputs": []},
            ]}
            (folder / "state.json").write_text(json.dumps(state))
            (root / "workflow/index.json").write_text(json.dumps({"schema_version": 1, "primary": "demo"}))
            (root / "dep.txt").write_text("two\n")
            reopen_stage(root, "A", "dependency changed", "demo", write=True)
            reopened = json.loads((folder / "state.json").read_text())
            self.assertEqual(reopened["stages"][0]["status"], "active")
            self.assertEqual(reopened["stages"][1]["status"], "stale")
            pin_workflow(root, "demo", write=True)
        finally:
            temp.cleanup()

    def test_historical_completed_record_does_not_require_live_files(self):
        temp, root = init_repo()
        try:
            folder = root / "workflow/completed/demo"
            folder.mkdir(parents=True)
            sha = current_commit(root)
            state = {"schema_version": 1, "workflow_id": "demo", "title": "demo", "status": "completed", "active_stage": None, "provenance": {"started_from_commit": sha, "validated_commit": sha}, "stages": [{"id": "A", "status": "certified", "context": "workflow/completed/demo/missing-context.md", "depends_on_stages": [], "depends_on": [{"path": "gone.txt", "blob": "0" * 40}], "outputs": ["gone-output.txt"]}]}
            path = folder / "state.json"
            path.write_text(json.dumps(state))
            errors = validate_state(root, path, historical=True)
            self.assertFalse(any("missing" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_completed_workflow_rejects_unfinished_stage(self):
        temp, root = init_repo()
        try:
            folder = root / "workflow/completed/demo"
            folder.mkdir(parents=True)
            sha = current_commit(root)
            state = {"schema_version": 1, "workflow_id": "demo", "title": "demo", "status": "completed", "active_stage": None, "provenance": {"started_from_commit": sha, "validated_commit": sha}, "stages": [{"id": "A", "status": "pending", "context": "workflow/completed/demo/CONTEXT.md", "depends_on_stages": [], "depends_on": [], "outputs": []}]}
            path = folder / "state.json"
            path.write_text(json.dumps(state))
            errors = validate_state(root, path, historical=True)
            self.assertTrue(any("non-certified" in error for error in errors))
        finally:
            temp.cleanup()

    def test_read_only_execution_rejects_write_paths(self):
        temp, root = init_repo()
        try:
            with self.assertRaisesRegex(ValueError, "cannot declare write paths"):
                create_workflow(root, "audit", mode="read-only-audit", write_paths=["src/**"])
        finally:
            temp.cleanup()

    def test_identity_mismatch_and_duplicate_fail_closed(self):
        temp, root = init_repo()
        try:
            for folder_name in ("one", "two"):
                folder = root / "workflow/active" / folder_name
                folder.mkdir(parents=True)
                (folder / "state.json").write_text(json.dumps({"schema_version": 1, "workflow_id": "same", "status": "active"}))
            with self.assertRaises(ValueError):
                active_workflows(root)
            self.assertTrue(validate_index(root))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
