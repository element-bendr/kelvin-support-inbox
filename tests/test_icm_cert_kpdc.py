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
from icm_lifecycle import validate_lifecycle
from icm_protected import validate_protected_changes


class KPDCCertificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", self.root / ".icm/schema")
        self.graph = json.loads(
            (REPO_ROOT / "tests/fixtures/icm-graph/certification/kpdc-school.json").read_text(encoding="utf-8")
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_kpdc_fixture_is_structurally_valid(self):
        diagnostics = validate_graph(self.root, self.graph)
        self.assertEqual(graph_status(diagnostics), "PASS", diagnostics)

    def test_kpdc_execution_lifecycle_is_valid(self):
        self.assertEqual(validate_lifecycle(self.graph), [])

    def test_school_app_change_is_allowed(self):
        self.assertEqual(
            validate_protected_changes(self.graph, ["apps/school/app/page.tsx"]),
            [],
        )

    def test_protected_sibling_apps_are_denied(self):
        for path in [
            "apps/college/app/page.tsx",
            "apps/law-college/app/page.tsx",
            "apps/admin/app/page.tsx",
        ]:
            with self.subTest(path=path):
                diagnostics = validate_protected_changes(self.graph, [path])
                self.assertTrue(any(item["code"] == "protected.denied-change" for item in diagnostics))

    def test_shared_packages_require_explicit_approval(self):
        path = "packages/content/src/mock/school.ts"
        diagnostics = validate_protected_changes(self.graph, [path])
        self.assertTrue(any(item["code"] == "protected.approval-required" for item in diagnostics))
        self.assertEqual(
            validate_protected_changes(
                self.graph,
                [path],
                approvals=["protected_resource.shared-packages"],
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
