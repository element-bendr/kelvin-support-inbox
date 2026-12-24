from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from workflow_lib import git_blob, stage_staleness, validate_state


class WorkflowGraphTests(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / "workflow/active/demo").mkdir(parents=True)
        (root / "workflow/active/demo/CONTEXT.md").write_text("# demo\n", encoding="utf-8")
        (root / "dep.txt").write_text("one\n", encoding="utf-8")
        return temp, root

    def state(self, stages, active_stage="A"):
        return {
            "schema_version": 1,
            "workflow_id": "demo",
            "title": "demo",
            "status": "active",
            "active_stage": active_stage,
            "stages": stages,
        }

    def stage(self, stage_id, upstream=None, depends=None, status="pending"):
        return {
            "id": stage_id,
            "status": status,
            "context": "workflow/active/demo/CONTEXT.md",
            "depends_on_stages": upstream or [],
            "depends_on": depends or [],
            "outputs": [],
        }

    def write_state(self, root, value):
        path = root / "workflow/active/demo/state.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_self_dependency_fails(self):
        temp, root = self.make_repo()
        try:
            state = self.state([self.stage("A", ["A"], status="active")])
            errors = validate_state(root, self.write_state(root, state))
            self.assertTrue(any("A -> A" in error for error in errors))
        finally:
            temp.cleanup()

    def test_two_node_cycle_fails(self):
        temp, root = self.make_repo()
        try:
            state = self.state([
                self.stage("A", ["B"], status="active"),
                self.stage("B", ["A"]),
            ])
            errors = validate_state(root, self.write_state(root, state))
            self.assertTrue(any("stage dependency cycle" in error for error in errors))
        finally:
            temp.cleanup()

    def test_three_node_cycle_fails(self):
        temp, root = self.make_repo()
        try:
            state = self.state([
                self.stage("A", ["B"], status="active"),
                self.stage("B", ["C"]),
                self.stage("C", ["A"]),
            ])
            errors = validate_state(root, self.write_state(root, state))
            self.assertTrue(any("stage dependency cycle" in error for error in errors))
        finally:
            temp.cleanup()

    def test_valid_dag_passes_cycle_validation(self):
        temp, root = self.make_repo()
        try:
            state = self.state([
                self.stage("A", status="active"),
                self.stage("B", ["A"]),
                self.stage("C", ["B"]),
            ])
            errors = validate_state(root, self.write_state(root, state))
            self.assertFalse(any("stage dependency cycle" in error for error in errors))
        finally:
            temp.cleanup()

    def test_unrelated_stage_remains_current(self):
        temp, root = self.make_repo()
        try:
            expected = git_blob(root, "dep.txt")
            state = self.state([
                self.stage("A", depends=[{"path": "dep.txt", "blob": expected}], status="active"),
                self.stage("B", ["A"]),
                self.stage("C"),
            ])
            (root / "dep.txt").write_text("two\n", encoding="utf-8")
            report = stage_staleness(root, state)
            self.assertTrue(report["A"]["stale"])
            self.assertTrue(report["B"]["stale"])
            self.assertFalse(report["C"]["stale"])
        finally:
            temp.cleanup()

    def test_transitive_staleness_propagates_four_stages(self):
        temp, root = self.make_repo()
        try:
            expected = git_blob(root, "dep.txt")
            state = self.state([
                self.stage("A", depends=[{"path": "dep.txt", "blob": expected}], status="active"),
                self.stage("B", ["A"]),
                self.stage("C", ["B"]),
                self.stage("D", ["C"]),
            ])
            (root / "dep.txt").write_text("two\n", encoding="utf-8")
            report = stage_staleness(root, state)
            self.assertTrue(all(report[name]["stale"] for name in ["A", "B", "C", "D"]))
        finally:
            temp.cleanup()

    def test_unpinned_dependency_is_reported_not_stale(self):
        temp, root = self.make_repo()
        try:
            state = self.state([
                self.stage("A", depends=[{"path": "dep.txt", "blob": None}], status="active")
            ])
            report = stage_staleness(root, state)
            self.assertFalse(report["A"]["stale"])
            self.assertEqual(report["A"]["unpinned"], ["dep.txt"])
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
