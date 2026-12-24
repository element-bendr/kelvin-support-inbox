from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_lifecycle import validate_lifecycle


def node(node_id: str, node_type: str, status: str) -> dict:
    return {
        "schema_version": 1,
        "id": node_id,
        "type": node_type,
        "title": node_id,
        "status": status,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {},
    }


def edge(edge_id: str, edge_type: str, source: str, target: str) -> dict:
    return {
        "schema_version": 1,
        "id": edge_id,
        "type": edge_type,
        "from": source,
        "to": target,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {},
    }


class LifecycleTests(unittest.TestCase):
    def test_invalid_execution_status_fails(self):
        graph = {"nodes": [node("task.a", "task", "vibing")], "edges": []}
        diagnostics = validate_lifecycle(graph)
        self.assertTrue(any(item["code"] == "lifecycle.invalid-status" for item in diagnostics))

    def test_active_task_requires_terminal_prerequisite(self):
        graph = {
            "nodes": [node("task.a", "task", "active"), node("task.b", "task", "pending")],
            "edges": [edge("edge.a-dep-b", "depends_on", "task.a", "task.b")],
        }
        diagnostics = validate_lifecycle(graph)
        self.assertTrue(any(item["code"] == "lifecycle.prerequisite-not-ready" for item in diagnostics))

    def test_pending_task_may_wait_on_pending_prerequisite(self):
        graph = {
            "nodes": [node("task.a", "task", "pending"), node("task.b", "task", "pending")],
            "edges": [edge("edge.a-dep-b", "depends_on", "task.a", "task.b")],
        }
        self.assertEqual(validate_lifecycle(graph), [])

    def test_terminal_workflow_cannot_contain_active_stage(self):
        graph = {
            "nodes": [node("workflow.a", "workflow", "completed"), node("stage.a-one", "stage", "active")],
            "edges": [edge("edge.workflow-stage", "contains", "workflow.a", "stage.a-one")],
        }
        diagnostics = validate_lifecycle(graph)
        self.assertTrue(any(item["code"] == "lifecycle.terminal-parent-has-open-child" for item in diagnostics))

    def test_terminal_task_requires_evidence_for_required_acceptance(self):
        graph = {
            "nodes": [
                node("task.a", "task", "completed"),
                {
                    "schema_version": 1,
                    "id": "acceptance_criterion.a",
                    "type": "acceptance_criterion",
                    "title": "A",
                    "origin": {"kind": "authored", "ref": "test"},
                    "attributes": {},
                },
            ],
            "edges": [edge("edge.task-requires-a", "requires", "task.a", "acceptance_criterion.a")],
        }
        diagnostics = validate_lifecycle(graph)
        self.assertTrue(any(item["code"] == "lifecycle.terminal-without-acceptance-evidence" for item in diagnostics))

    def test_evidence_allows_terminal_required_acceptance(self):
        graph = {
            "nodes": [
                node("task.a", "task", "completed"),
                {
                    "schema_version": 1,
                    "id": "acceptance_criterion.a",
                    "type": "acceptance_criterion",
                    "title": "A",
                    "origin": {"kind": "authored", "ref": "test"},
                    "attributes": {},
                },
                {
                    "schema_version": 1,
                    "id": "evidence.a",
                    "type": "evidence",
                    "title": "Evidence",
                    "origin": {"kind": "generated", "ref": "test"},
                    "attributes": {},
                },
            ],
            "edges": [
                edge("edge.task-requires-a", "requires", "task.a", "acceptance_criterion.a"),
                edge("edge.evidence-satisfies-a", "satisfies", "evidence.a", "acceptance_criterion.a"),
            ],
        }
        self.assertEqual(validate_lifecycle(graph), [])


if __name__ == "__main__":
    unittest.main()
