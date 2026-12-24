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


class AuthorityEngineCertificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", self.root / ".icm/schema")
        self.graph = json.loads(
            (REPO_ROOT / "tests/fixtures/icm-graph/certification/authority-engine.json").read_text(encoding="utf-8")
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_greenfield_fixture_is_structurally_valid(self):
        diagnostics = validate_graph(self.root, self.graph)
        self.assertEqual(graph_status(diagnostics), "PASS", diagnostics)

    def test_blocked_future_stages_are_valid_lifecycle_state(self):
        self.assertEqual(validate_lifecycle(self.graph), [])

    def test_canonical_methodology_is_immutable(self):
        diagnostics = validate_protected_changes(
            self.graph,
            ["references/methodology/s41598-026-69786-8.pdf"],
        )
        self.assertTrue(any(item["code"] == "protected.denied-change" for item in diagnostics))

    def test_runtime_area_is_not_accidentally_protected_by_methodology_rule(self):
        self.assertEqual(validate_protected_changes(self.graph, ["packages/void-engine/index.ts"]), [])

    def test_status_and_handoff_preserve_blocked_future_work(self):
        status = render_status(self.root, self.graph)
        handoff = render_handoff(self.root, self.graph)
        self.assertIn("stage.methodology-scope", status)
        self.assertIn("stage.void-engine", status)
        self.assertIn("protected_resource.methodology", handoff)


if __name__ == "__main__":
    unittest.main()
