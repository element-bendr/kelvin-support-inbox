from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_init import initialize_repository
from icm_validate import validate_repository


class ICMValidateTests(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".git").mkdir()
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        (root / "README.md").write_text("# Demo\n", encoding="utf-8")
        (root / "workflow/active/demo").mkdir(parents=True)
        (root / "workflow/active/demo/CONTEXT.md").write_text(
            "# Build\n\n"
            "## Authority / ownership\n- repo: demo\n\n"
            "## Inputs\n- none\n\n"
            "## Objective\nBuild\n\n"
            "## In Scope\n- demo\n\n"
            "## Out of Scope\n- none\n\n"
            "## Dependencies\n- none\n\n"
            "## Process\n1. Build\n\n"
            "## Outputs\n- none\n\n"
            "## Acceptance\n- passes\n\n"
            "## Verify\n- tests\n\n"
            "## Protected State\n- none\n\n"
            "## Known closed decisions\n- none\n\n"
            "## Stop Conditions\n- failure\n",
            encoding="utf-8",
        )
        (root / "workflow/active/demo/state.json").write_text(
            json.dumps({
                "schema_version": 1,
                "workflow_id": "demo",
                "title": "Demo",
                "status": "active",
                "active_stage": "01-build",
                "provenance": {"started_from_commit": None, "validated_commit": None},
                "execution": {
                    "mode": "implementation",
                    "branch": "feat/demo",
                    "worktree": ".",
                    "owner": "tester",
                    "write_paths": ["*"]
                },
                "stages": [{
                    "id": "01-build",
                    "status": "active",
                    "context": "workflow/active/demo/CONTEXT.md",
                    "depends_on_stages": [],
                    "depends_on": [],
                    "outputs": [],
                    "completion_report": "workflow/active/demo/output/completion-report.md"
                }]
            }),
            encoding="utf-8",
        )
        (root / "workflow/index.json").write_text(
            json.dumps({"schema_version": 1, "primary": "demo"}),
            encoding="utf-8",
        )
        return temp, root

    def test_missing_graph_fails(self):
        temp, root = self.make_repo()
        try:
            report = validate_repository(root)
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any(item["code"] == "graph.missing" for item in report["diagnostics"]))
        finally:
            temp.cleanup()

    def test_partial_graph_store_reports_corruption_not_missing(self):
        temp, root = self.make_repo()
        try:
            graph_root = root / ".icm/graph"
            graph_root.mkdir(parents=True)
            (graph_root / "nodes.jsonl").write_text("", encoding="utf-8")
            report = validate_repository(root)
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any(
                item["code"] == "graph.load" and "incomplete graph store" in item["message"]
                for item in report["diagnostics"]
            ), report["diagnostics"])
            self.assertFalse(any(item["code"] == "graph.missing" for item in report["diagnostics"]))
        finally:
            temp.cleanup()

    def test_initialized_coherent_repo_passes(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            report = validate_repository(root)
            self.assertEqual(report["status"], "PASS", report["diagnostics"])
        finally:
            temp.cleanup()

    def test_source_change_marks_canonical_graph_stale(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            (root / "README.md").write_text("# Changed Demo\n", encoding="utf-8")
            report = validate_repository(root)
            self.assertTrue(any(
                item["code"] == "graph.source-stale"
                for item in report["diagnostics"]
            ), report["diagnostics"])
        finally:
            temp.cleanup()

    def test_untracked_graph_mutation_fails(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            nodes_path = root / ".icm/graph/nodes.jsonl"
            nodes = [
                json.loads(line)
                for line in nodes_path.read_text(encoding="utf-8").splitlines()
                if line
            ]
            nodes[0]["title"] = "Mutated outside compiler flow"
            nodes_path.write_text(
                "".join(
                    json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n"
                    for item in nodes
                ),
                encoding="utf-8",
            )
            report = validate_repository(root)
            self.assertTrue(any(
                item["code"] == "graph.untracked-mutation"
                for item in report["diagnostics"]
            ), report["diagnostics"])
        finally:
            temp.cleanup()

    def test_missing_source_state_fails(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            (root / ".icm/state/source.json").unlink()
            report = validate_repository(root)
            self.assertTrue(any(
                item["code"] == "graph.source-state"
                for item in report["diagnostics"]
            ), report["diagnostics"])
        finally:
            temp.cleanup()

    def test_projection_symlink_escape_fails_validation_without_reading_outside(self):
        temp, root = self.make_repo()
        outside_tmp = tempfile.TemporaryDirectory()
        try:
            initialize_repository(root, write=True)
            outside = Path(outside_tmp.name) / "outside-workflow.md"
            outside.write_text("SHOULD NOT BE READ\n", encoding="utf-8")
            projection = root / ".icm/generated/WORKFLOW.md"
            projection.unlink()
            try:
                projection.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            report = validate_repository(root)
            self.assertTrue(any(
                item["code"] == "projection.path"
                for item in report["diagnostics"]
            ), report["diagnostics"])
        finally:
            outside_tmp.cleanup()
            temp.cleanup()

    def test_projection_drift_fails(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            path = root / ".icm/generated/WORKFLOW.md"
            path.write_text("tampered\n", encoding="utf-8")
            report = validate_repository(root)
            self.assertTrue(any(item["code"] == "projection.drift" for item in report["diagnostics"]))
        finally:
            temp.cleanup()

    def test_blocking_unresolved_fails(self):
        temp, root = self.make_repo()
        try:
            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stages"][0]["depends_on"] = [{"path": "missing.txt", "blob": None}]
            state_path.write_text(json.dumps(state), encoding="utf-8")
            initialize_repository(root, write=True)
            report = validate_repository(root)
            self.assertTrue(any(item["code"] == "graph.unresolved-blocking" for item in report["diagnostics"]))
        finally:
            temp.cleanup()

    def test_satisfied_acceptance_without_evidence_fails(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            nodes_path = root / ".icm/graph/nodes.jsonl"
            nodes = [json.loads(line) for line in nodes_path.read_text(encoding="utf-8").splitlines() if line]
            nodes.append({
                "schema_version": 1,
                "id": "acceptance_criterion.claim",
                "type": "acceptance_criterion",
                "title": "Claim",
                "status": "satisfied",
                "origin": {"kind": "authored", "ref": "test"},
                "attributes": {}
            })
            nodes_path.write_text("".join(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n" for item in sorted(nodes, key=lambda item: item["id"])), encoding="utf-8")
            report = validate_repository(root)
            self.assertTrue(any(item["code"] == "acceptance.claim-without-evidence" for item in report["diagnostics"]))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
