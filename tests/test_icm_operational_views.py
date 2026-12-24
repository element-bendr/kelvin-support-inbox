from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_graph_render import ProjectionError, render_handoff, render_status


class OperationalProjectionTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        return temp, root

    def graph(self):
        return {
            "schema_version": 1,
            "nodes": [
                {"schema_version":1,"id":"project.demo","type":"project","title":"Demo","status":"active","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"workflow.demo","type":"workflow","title":"Demo workflow","status":"active","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"stage.demo-build","type":"stage","title":"Build","status":"active","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"task.demo-next","type":"task","title":"Next task","status":"pending","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"unresolved.api-key","type":"unresolved","title":"Missing API key decision","status":"open","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"decision.stack","type":"decision","title":"Use stack","status":"accepted","origin":{"kind":"authored","ref":"test"},"attributes":{}}
            ],
            "edges": [
                {"schema_version":1,"id":"edge.project-workflow","type":"contains","from":"project.demo","to":"workflow.demo","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"edge.workflow-stage","type":"contains","from":"workflow.demo","to":"stage.demo-build","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"edge.stage-next","type":"contains","from":"stage.demo-build","to":"task.demo-next","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"edge.project-decision","type":"contains","from":"project.demo","to":"decision.stack","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                {"schema_version":1,"id":"edge.project-unresolved","type":"contains","from":"project.demo","to":"unresolved.api-key","origin":{"kind":"authored","ref":"test"},"attributes":{}}
            ]
        }

    def test_status_contains_active_and_next_actionable(self):
        temp, root = self.make_root()
        try:
            text = render_status(root, self.graph())
            self.assertIn("stage.demo-build", text)
            self.assertIn("task.demo-next", text)
            self.assertIn("unresolved.api-key", text)
        finally:
            temp.cleanup()

    def test_status_refuses_lifecycle_invalid_graph(self):
        temp, root = self.make_root()
        try:
            graph = self.graph()
            workflow = next(node for node in graph["nodes"] if node["id"] == "workflow.demo")
            workflow["status"] = "completed"
            with self.assertRaisesRegex(ProjectionError, "lifecycle.terminal-parent-has-open-child"):
                render_status(root, graph)
        finally:
            temp.cleanup()

    def test_handoff_refuses_lifecycle_invalid_graph(self):
        temp, root = self.make_root()
        try:
            graph = self.graph()
            workflow = next(node for node in graph["nodes"] if node["id"] == "workflow.demo")
            workflow["status"] = "completed"
            with self.assertRaisesRegex(ProjectionError, "lifecycle.terminal-parent-has-open-child"):
                render_handoff(root, graph)
        finally:
            temp.cleanup()

    def test_handoff_is_bounded_state_transfer(self):
        temp, root = self.make_root()
        try:
            text = render_handoff(root, self.graph())
            self.assertIn("Canonical machine state", text)
            self.assertIn("Current execution", text)
            self.assertIn("Next actionable", text)
            self.assertIn("Active decisions", text)
            self.assertIn("decision.stack", text)
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
