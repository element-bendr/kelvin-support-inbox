from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_audit import audit_repository, write_audit_proposal
from icm_init import InitConflict, initialize_repository
from icm_graph_store import load_graph


class ICMInitTests(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".git").mkdir()
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        (root / "README.md").write_text("# Demo Project\n", encoding="utf-8")
        (root / "workflow/active/demo").mkdir(parents=True)
        (root / "workflow/active/demo/CONTEXT.md").write_text("# Build Stage\n", encoding="utf-8")
        (root / "workflow/active/demo/state.json").write_text(
            json.dumps({
                "schema_version": 1,
                "workflow_id": "demo",
                "title": "Demo Workflow",
                "status": "active",
                "active_stage": "01-build",
                "stages": [{
                    "id": "01-build",
                    "status": "active",
                    "context": "workflow/active/demo/CONTEXT.md",
                    "depends_on_stages": [],
                    "depends_on": [],
                    "outputs": []
                }]
            }),
            encoding="utf-8",
        )
        return temp, root

    def test_default_is_dry_run(self):
        temp, root = self.make_repo()
        try:
            result = initialize_repository(root)
            self.assertTrue(result["changes"])
            self.assertEqual(result["written"], [])
            self.assertFalse((root / ".icm/graph/nodes.jsonl").exists())
        finally:
            temp.cleanup()

    def test_write_materializes_graph_and_projections(self):
        temp, root = self.make_repo()
        try:
            result = initialize_repository(root, write=True)
            self.assertTrue(result["written"])
            self.assertTrue((root / ".icm/graph/nodes.jsonl").is_file())
            self.assertTrue((root / ".icm/generated/WORKFLOW.md").is_file())
            self.assertTrue((root / ".icm/state/source.json").is_file())
            self.assertTrue(load_graph(root)["nodes"])
        finally:
            temp.cleanup()

    def test_second_identical_init_is_noop(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            result = initialize_repository(root, write=True)
            self.assertEqual(result["changes"], [])
            self.assertEqual(result["written"], [])
            self.assertTrue(result["already_initialized"])
        finally:
            temp.cleanup()

    def test_existing_different_graph_fails_closed(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["title"] = "Changed Workflow"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(InitConflict, "already exists and differs"):
                initialize_repository(root)
        finally:
            temp.cleanup()

    def test_stale_written_audit_proposal_is_rejected(self):
        temp, root = self.make_repo()
        try:
            report = audit_repository(root)
            write_audit_proposal(root, report)
            (root / "README.md").write_text("# Changed Project\n", encoding="utf-8")
            with self.assertRaisesRegex(InitConflict, "audit inputs changed"):
                initialize_repository(root)
        finally:
            temp.cleanup()

    def test_proposal_without_current_audit_contract_is_rejected(self):
        temp, root = self.make_repo()
        try:
            report = audit_repository(root)
            report.pop("audit_contract_version", None)
            target = write_audit_proposal(root, report)
            self.assertTrue(target.is_file())
            with self.assertRaisesRegex(InitConflict, "audit contract is missing or stale"):
                initialize_repository(root)
        finally:
            temp.cleanup()

    def test_corrupt_source_receipt_can_be_repaired_by_explicit_init(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            receipt = root / ".icm/state/source.json"
            receipt.write_text("{broken}\n", encoding="utf-8")
            dry_run = initialize_repository(root)
            self.assertIn(".icm/state/source.json", dry_run["changes"])
            repaired = initialize_repository(root, write=True)
            self.assertIn(".icm/state/source.json", repaired["written"])
        finally:
            temp.cleanup()

    def test_written_audit_proposal_is_preferred(self):
        temp, root = self.make_repo()
        try:
            report = audit_repository(root)
            write_audit_proposal(root, report)
            result = initialize_repository(root)
            self.assertEqual(result["source"], ".icm/audit/proposal.json")
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
