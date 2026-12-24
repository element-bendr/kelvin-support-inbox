from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_graph_render import GENERATED_HEADER, ProjectionError, render_projections, write_projections


class GraphProjectionTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        return temp, root

    def fixture(self, relative: str) -> dict:
        return json.loads(
            (REPO_ROOT / "tests/fixtures/icm-graph" / relative).read_text(encoding="utf-8")
        )

    def test_render_is_deterministic(self):
        temp, root = self.make_root()
        try:
            graph = self.fixture("valid/minimal-graph.json")
            first = render_projections(root, graph)
            second = render_projections(root, graph)
            self.assertEqual(first, second)
        finally:
            temp.cleanup()

    def test_every_projection_is_marked_generated(self):
        temp, root = self.make_root()
        try:
            projections = render_projections(root, self.fixture("valid/minimal-graph.json"))
            self.assertTrue(projections)
            self.assertTrue(all(content.startswith(GENERATED_HEADER) for content in projections.values()))
        finally:
            temp.cleanup()

    def test_workflow_projection_contains_execution_nodes(self):
        temp, root = self.make_root()
        try:
            workflow = render_projections(root, self.fixture("valid/minimal-graph.json"))["WORKFLOW.md"]
            self.assertIn("workflow.graph-compiler", workflow)
            self.assertIn("task.define-schema", workflow)
        finally:
            temp.cleanup()

    def test_dependency_projection_is_explicit_when_empty(self):
        temp, root = self.make_root()
        try:
            dependencies = render_projections(root, self.fixture("valid/minimal-graph.json"))["DEPENDENCIES.md"]
            self.assertIn("Dependency nodes", dependencies)
            self.assertIn("- none", dependencies)
        finally:
            temp.cleanup()

    def test_invalid_graph_refuses_projection(self):
        temp, root = self.make_root()
        try:
            with self.assertRaisesRegex(ProjectionError, "invalid operational graph"):
                render_projections(root, self.fixture("invalid/dangling-edge.json"))
        finally:
            temp.cleanup()

    def test_write_is_idempotent(self):
        temp, root = self.make_root()
        try:
            graph = self.fixture("valid/minimal-graph.json")
            first = write_projections(root, graph)
            second = write_projections(root, graph)
            self.assertEqual(first, [
                ".icm/generated/DEPENDENCIES.md",
                ".icm/generated/GRAPH.md",
                ".icm/generated/HANDOFF.md",
                ".icm/generated/PROTECTED_STATE.md",
                ".icm/generated/STATUS.md",
                ".icm/generated/WORKFLOW.md",
            ])
            self.assertEqual(second, [])
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
