from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_graph_validate import graph_status, validate_graph


class GraphValidatorTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        return temp, root

    def fixture(self, relative: str) -> dict:
        path = REPO_ROOT / "tests/fixtures/icm-graph" / relative
        return json.loads(path.read_text(encoding="utf-8"))

    def test_valid_minimal_graph_passes(self):
        temp, root = self.make_root()
        try:
            diagnostics = validate_graph(root, self.fixture("valid/minimal-graph.json"))
            self.assertEqual(graph_status(diagnostics), "PASS", diagnostics)
        finally:
            temp.cleanup()

    def test_dangling_edge_fails(self):
        temp, root = self.make_root()
        try:
            diagnostics = validate_graph(root, self.fixture("invalid/dangling-edge.json"))
            self.assertEqual(graph_status(diagnostics), "FAIL")
            self.assertTrue(any(item["code"] == "edge.missing-target" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_illegal_endpoint_pair_fails(self):
        temp, root = self.make_root()
        try:
            diagnostics = validate_graph(root, self.fixture("invalid/illegal-edge-endpoints.json"))
            self.assertEqual(graph_status(diagnostics), "FAIL")
            self.assertTrue(any(item["code"] == "edge.source-type" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_execution_cycle_fails(self):
        temp, root = self.make_root()
        try:
            diagnostics = validate_graph(root, self.fixture("invalid/execution-cycle.json"))
            self.assertTrue(any(item["code"] == "graph.execution-cycle" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_node_prefix_must_match_type(self):
        temp, root = self.make_root()
        try:
            graph = self.fixture("valid/minimal-graph.json")
            graph["nodes"][0]["id"] = "task.wrong-prefix"
            diagnostics = validate_graph(root, graph)
            self.assertTrue(any(item["code"] == "node.id-prefix" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_contains_cycle_fails(self):
        temp, root = self.make_root()
        try:
            graph = {
                "schema_version": 1,
                "nodes": [
                    {"schema_version":1,"id":"system.a","type":"system","title":"A","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                    {"schema_version":1,"id":"system.b","type":"system","title":"B","origin":{"kind":"authored","ref":"test"},"attributes":{}}
                ],
                "edges": [
                    {"schema_version":1,"id":"edge.a-b","type":"contains","from":"system.a","to":"system.b","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                    {"schema_version":1,"id":"edge.b-a","type":"contains","from":"system.b","to":"system.a","origin":{"kind":"authored","ref":"test"},"attributes":{}}
                ]
            }
            diagnostics = validate_graph(root, graph)
            self.assertTrue(any(item["code"] == "graph.contains-cycle" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_orphan_execution_fails_but_project_root_may_stand_alone(self):
        temp, root = self.make_root()
        try:
            graph = {
                "schema_version": 1,
                "nodes": [
                    {"schema_version":1,"id":"project.root","type":"project","title":"Root","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                    {"schema_version":1,"id":"task.orphan","type":"task","title":"Orphan","origin":{"kind":"authored","ref":"test"},"attributes":{}}
                ],
                "edges": []
            }
            diagnostics = validate_graph(root, graph)
            self.assertTrue(any(item["code"] == "graph.orphan-execution" for item in diagnostics))
            self.assertFalse(any(item["subject"] == "project.root" and "orphan" in item["code"] for item in diagnostics))
        finally:
            temp.cleanup()

    def test_orphan_knowledge_warns(self):
        temp, root = self.make_root()
        try:
            graph = {
                "schema_version": 1,
                "nodes": [
                    {"schema_version":1,"id":"decision.lonely","type":"decision","title":"Lonely","origin":{"kind":"authored","ref":"test"},"attributes":{}}
                ],
                "edges": []
            }
            diagnostics = validate_graph(root, graph)
            self.assertEqual(graph_status(diagnostics), "WARN")
            self.assertTrue(any(item["code"] == "graph.orphan-knowledge" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_graph_extra_property_fails_schema_contract(self):
        temp, root = self.make_root()
        try:
            graph = self.fixture("valid/minimal-graph.json")
            graph["unexpected"] = True
            diagnostics = validate_graph(root, graph)
            self.assertTrue(any(item["code"] == "graph.extra" for item in diagnostics))
        finally:
            temp.cleanup()

    def test_declared_string_bounds_are_enforced(self):
        temp, root = self.make_root()
        try:
            graph = self.fixture("valid/minimal-graph.json")
            graph["nodes"][0]["title"] = "x" * 241
            graph["nodes"][0]["status"] = "s" * 65
            graph["nodes"][0]["origin"]["note"] = "n" * 501
            graph["edges"][0]["id"] = "edge." + ("x" * 196)
            diagnostics = validate_graph(root, graph)
            length_failures = [item for item in diagnostics if item["code"] == "record.string-length"]
            self.assertGreaterEqual(len(length_failures), 4, diagnostics)
        finally:
            temp.cleanup()

    def test_diagnostics_are_deterministically_sorted(self):
        temp, root = self.make_root()
        try:
            graph = {
                "schema_version": 1,
                "nodes": [
                    {"schema_version":1,"id":"task.b","type":"task","title":"B","origin":{"kind":"authored","ref":"test"},"attributes":{}},
                    {"schema_version":1,"id":"task.a","type":"task","title":"A","origin":{"kind":"authored","ref":"test"},"attributes":{}}
                ],
                "edges": []
            }
            diagnostics = validate_graph(root, graph)
            self.assertEqual(diagnostics, sorted(
                diagnostics,
                key=lambda item: (0 if item["severity"] == "FAIL" else 1, item["code"], item["subject"], item["message"])
            ))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
