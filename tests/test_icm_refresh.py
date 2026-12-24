from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_audit import audit_repository
from icm_graph_store import load_graph, replace_graph
from icm_init import initialize_repository
from icm_refresh import RefreshConflict, refresh_repository
from icm_source_state import load_source_state
from icm_validate import validate_repository


class ICMRefreshTests(unittest.TestCase):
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

    def test_identical_refresh_is_noop(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            result = refresh_repository(root)
            self.assertEqual(result["changes"], [])
            self.assertFalse(result["graph_changed"])
            self.assertFalse(result["recovery_mode"])
            self.assertTrue(result["already_fresh"])
        finally:
            temp.cleanup()

    def test_source_change_refreshes_graph_and_returns_validation_to_pass(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["title"] = "Demo Updated"
            state_path.write_text(json.dumps(state), encoding="utf-8")

            stale = validate_repository(root)
            self.assertTrue(any(item["code"] == "graph.source-stale" for item in stale["diagnostics"]))

            before = load_graph(root)
            dry = refresh_repository(root)
            self.assertTrue(dry["graph_changed"])
            self.assertTrue(dry["changes"])
            self.assertEqual(load_graph(root), before)

            result = refresh_repository(root, write=True)
            self.assertTrue(result["written"])
            refreshed = load_graph(root)
            workflow = next(node for node in refreshed["nodes"] if node["id"] == "workflow.demo")
            self.assertEqual(workflow["title"], "Demo Updated")
            self.assertEqual(validate_repository(root)["status"], "PASS")
        finally:
            temp.cleanup()

    def test_untracked_graph_mutation_refuses_refresh(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            nodes_path = root / ".icm/graph/nodes.jsonl"
            nodes = [
                json.loads(line)
                for line in nodes_path.read_text(encoding="utf-8").splitlines()
                if line
            ]
            nodes[0]["title"] = "Manual mutation"
            nodes_path.write_text(
                "".join(
                    json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n"
                    for item in nodes
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RefreshConflict, "untracked changes"):
                refresh_repository(root)
        finally:
            temp.cleanup()

    def test_interrupted_refresh_recovery_is_allowed_only_for_fresh_candidate(self):
        temp, root = self.make_repo()
        try:
            initialize_repository(root, write=True)
            old_graph = load_graph(root)
            old_receipt = load_source_state(root)

            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["title"] = "Demo Updated"
            state_path.write_text(json.dumps(state), encoding="utf-8")

            candidate = audit_repository(root)["graph"]
            replace_graph(
                root,
                nodes=candidate["nodes"],
                edges=candidate["edges"],
                schema_version=candidate["schema_version"],
                expected_current=old_graph,
            )

            # Simulate a process dying before projections/source receipt update.
            self.assertEqual(load_source_state(root), old_receipt)
            recovery = refresh_repository(root)
            self.assertTrue(recovery["recovery_mode"])
            self.assertFalse(recovery["graph_changed"])

            written = refresh_repository(root, write=True)
            self.assertTrue(written["recovery_mode"])
            self.assertEqual(validate_repository(root)["status"], "PASS")
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
