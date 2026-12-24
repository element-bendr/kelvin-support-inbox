from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_admin as tool


class ReleaseAdminTests(unittest.TestCase):
    def test_required_ci_workflow_has_no_path_filters(self):
        path = ROOT / ".github/workflows/template-self-test.yml"
        if not path.is_file():
            self.skipTest("canonical self-test workflow removed in a child repository")
        workflow = path.read_text(encoding="utf-8")
        self.assertIn("pull_request:", workflow)
        self.assertIn("push:", workflow)
        self.assertNotIn("    paths:", workflow)

    def test_ruleset_contract_requires_full_main_enforcement(self):
        payload = tool.ruleset_payload()
        self.assertEqual(payload["target"], "branch")
        self.assertEqual(payload["enforcement"], "active")
        self.assertEqual(payload["bypass_actors"], [])
        self.assertEqual(payload["conditions"]["ref_name"]["include"], ["refs/heads/main"])
        self.assertEqual({r["type"] for r in payload["rules"]},
                         {"deletion", "non_fast_forward", "required_linear_history",
                          "pull_request", "required_status_checks"})
        tool.verify_ruleset(payload)

    def test_ruleset_rejects_missing_strict_checks_or_allowlisted_bypass(self):
        payload = tool.ruleset_payload()
        checks = next(r for r in payload["rules"] if r["type"] == "required_status_checks")
        checks["parameters"]["strict_required_status_checks_policy"] = False
        with self.assertRaisesRegex(tool.FinalizationError, "strict"):
            tool.verify_ruleset(payload)
        payload = tool.ruleset_payload()
        payload["bypass_actors"] = [{"actor_id": 1, "actor_type": "RepositoryRole", "bypass_mode": "always"}]
        with self.assertRaisesRegex(tool.FinalizationError, "bypass"):
            tool.verify_ruleset(payload)

    def test_ci_only_accepts_exact_main_push_success(self):
        good = {"head_sha": "a" * 40, "head_branch": "main", "event": "push",
                "name": "Canonical ICM Template Self-Test", "status": "completed", "conclusion": "success"}
        self.assertTrue(tool.successful_main_ci([good], "a" * 40))
        for key, invalid in [("head_sha", "b" * 40), ("event", "pull_request"),
                             ("head_branch", "feature"), ("status", "in_progress"),
                             ("conclusion", "failure"), ("name", "other")]:
            bad = {**good, key: invalid}
            with self.subTest(key=key):
                self.assertFalse(tool.successful_main_ci([bad], "a" * 40))

    def test_no_release_if_ruleset_missing_and_read_only(self):
        with patch.object(tool, "api", return_value=[]):
            self.assertFalse(tool.ensure_protection(apply=False))

    def test_ruleset_is_checked_after_creation(self):
        detail = tool.ruleset_payload() | {"id": 17}
        def fake_api(path, *, body=None):
            if path.endswith("/rulesets?per_page=100"):
                return []
            if path.endswith("/rulesets") and body:
                return {"id": 17}
            if path.endswith("/rulesets/17"):
                return detail
            if path.endswith("/branches/main"):
                return {"protected": True}
            raise AssertionError(path)
        with patch.object(tool, "api", side_effect=fake_api):
            self.assertTrue(tool.ensure_protection(apply=True))

    def test_release_rejects_conflicting_tag_before_publishing(self):
        with patch.object(tool, "optional_api", return_value={
            "object": {"type": "commit", "sha": "b" * 40}
        }):
            with self.assertRaisesRegex(tool.FinalizationError, "does not point"):
                tool.check_release("icm-v2.1.0", "a" * 40)

    def test_release_existing_matching_tag_and_published_release_is_idempotent(self):
        def optional(path):
            if "/git/ref/" in path:
                return {"object": {"type": "commit", "sha": "a" * 40}}
            return {"html_url": "https://github.com/element-bendr/icm-repo-template/releases/tag/icm-v2.1.0",
                    "draft": False, "prerelease": False}
        with patch.object(tool, "optional_api", side_effect=optional):
            self.assertTrue(tool.check_release("icm-v2.1.0", "a" * 40))

    def test_local_dirty_checkout_fails_closed(self):
        with patch.object(tool, "command", side_effect=["main", "a" * 40, " M VERSION"]):
            with self.assertRaisesRegex(tool.FinalizationError, "dirty"):
                tool.verify_local_sha("a" * 40)

    def test_apply_does_not_release_when_ci_missing(self):
        sha = "a" * 40
        def fake_api(path, *, body=None):
            if path == f"repos/{tool.REPO}":
                return {"full_name": tool.REPO, "default_branch": "main", "is_template": True}
            if path.endswith("/branches/main"):
                return {"commit": {"sha": sha}}
            if path.endswith("/actions/runs?branch=main&per_page=30"):
                return {"workflow_runs": []}
            raise AssertionError(path)
        with patch.object(tool, "api", side_effect=fake_api), patch.object(tool, "verify_local_sha"):
            with self.assertRaisesRegex(tool.FinalizationError, "no successful"):
                tool.finalize(apply=True)


if __name__ == "__main__":
    unittest.main()
