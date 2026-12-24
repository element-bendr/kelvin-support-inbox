from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_protected import ProtectedStateError, normalize_relative_path, validate_protected_changes


def resource(resource_id: str, path: str, policy: str, match: str = "exact") -> dict:
    return {
        "schema_version": 1,
        "id": resource_id,
        "type": "protected_resource",
        "title": resource_id,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {"path": path, "policy": policy, "match": match},
    }


class ProtectedStateTests(unittest.TestCase):
    def test_deny_exact_path_fails(self):
        graph = {"nodes": [resource("protected_resource.prod-env", ".env.production", "deny")], "edges": []}
        diagnostics = validate_protected_changes(graph, [".env.production"])
        self.assertTrue(any(item["code"] == "protected.denied-change" for item in diagnostics))

    def test_prefix_match_respects_path_boundary(self):
        graph = {"nodes": [resource("protected_resource.college", "apps/college", "deny", "prefix")], "edges": []}
        self.assertTrue(validate_protected_changes(graph, ["apps/college/index.ts"]))
        self.assertEqual(validate_protected_changes(graph, ["apps/college-old/index.ts"]), [])

    def test_approval_required_fails_without_explicit_node_approval(self):
        node_id = "protected_resource.migrations"
        graph = {"nodes": [resource(node_id, "migrations/**", "approval-required", "glob")], "edges": []}
        diagnostics = validate_protected_changes(graph, ["migrations/004.sql"])
        self.assertTrue(any(item["code"] == "protected.approval-required" for item in diagnostics))
        self.assertEqual(validate_protected_changes(graph, ["migrations/004.sql"], approvals=[node_id]), [])

    def test_leading_dot_filename_is_preserved(self):
        self.assertEqual(normalize_relative_path(".env.production"), ".env.production")

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ProtectedStateError):
            normalize_relative_path("../secret.txt")

    def test_unknown_policy_fails_closed(self):
        graph = {"nodes": [resource("protected_resource.bad", "x.txt", "maybe")], "edges": []}
        diagnostics = validate_protected_changes(graph, ["x.txt"])
        self.assertTrue(any(item["code"] == "protected.policy" for item in diagnostics))


if __name__ == "__main__":
    unittest.main()
