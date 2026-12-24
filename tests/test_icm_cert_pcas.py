from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_graph_render import render_handoff, render_status
from icm_graph_validate import graph_status, validate_graph
from icm_lifecycle import validate_lifecycle
from icm_protected import validate_protected_changes


class PCASCertificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", self.root / ".icm/schema")
        self.graph = json.loads(
            (REPO_ROOT / "tests/fixtures/icm-graph/certification/pcas.json").read_text(encoding="utf-8")
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_pcas_fixture_is_structurally_valid(self):
        diagnostics = validate_graph(self.root, self.graph)
        self.assertEqual(graph_status(diagnostics), "PASS", diagnostics)

    def test_p2_certification_has_linked_evidence(self):
        diagnostics = validate_lifecycle(self.graph)
        missing = [
            item for item in diagnostics
            if item["code"] == "lifecycle.terminal-without-acceptance-evidence"
            and item["subject"] == "stage.p2-evaluation"
        ]
        self.assertEqual(missing, [], diagnostics)

    def test_intentional_p3_block_is_lifecycle_valid(self):
        diagnostics = validate_lifecycle(self.graph)
        self.assertFalse(
            any(item["subject"] in {"stage.p3-application", "task.p3-00"} for item in diagnostics),
            diagnostics,
        )

    def test_p3_canon_conflict_is_preserved_as_blocking_unresolved_state(self):
        unresolved = [
            node for node in self.graph["nodes"]
            if node["id"] == "unresolved.p3-entry-state"
        ][0]
        self.assertEqual(unresolved["status"], "blocking")
        blockers = [
            edge for edge in self.graph["edges"]
            if edge["from"] == "unresolved.p3-entry-state" and edge["type"] == "blocks"
        ]
        self.assertEqual(
            {edge["to"] for edge in blockers},
            {"stage.p3-application", "task.p3-00"},
        )

    def test_production_migrations_require_explicit_approval(self):
        path = "migrations/0007_p3_packet.sql"
        diagnostics = validate_protected_changes(self.graph, [path])
        self.assertTrue(any(item["code"] == "protected.approval-required" for item in diagnostics))
        self.assertEqual(
            validate_protected_changes(
                self.graph,
                [path],
                approvals=["protected_resource.migrations"],
            ),
            [],
        )

    def test_security_policy_requires_explicit_approval(self):
        diagnostics = validate_protected_changes(self.graph, ["docs/SECURITY_DESIGN.md"])
        self.assertTrue(any(item["code"] == "protected.approval-required" for item in diagnostics))

    def test_normal_p3_source_change_is_not_overblocked(self):
        self.assertEqual(
            validate_protected_changes(self.graph, ["src/application/packet.ts"]),
            [],
        )

    def test_status_and_handoff_surface_unresolved_canon_conflict(self):
        status = render_status(self.root, self.graph)
        handoff = render_handoff(self.root, self.graph)
        self.assertIn("unresolved.p3-entry-state", status)
        self.assertIn("unresolved.p3-entry-state", handoff)
        self.assertIn("actor.human-operator", handoff)


if __name__ == "__main__":
    unittest.main()
