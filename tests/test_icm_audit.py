from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_audit import _slug, audit_repository, write_audit_proposal


class ICMAuditTests(unittest.TestCase):
    def make_repo(self, *, suffix=""):
        temp = tempfile.TemporaryDirectory(suffix=suffix)
        root = Path(temp.name)
        (root / ".git").mkdir()
        (root / ".icm").mkdir()
        shutil.copytree(REPO_ROOT / ".icm/schema", root / ".icm/schema")
        (root / "README.md").write_text("# Demo Project\n", encoding="utf-8")
        (root / "workflow/active/demo").mkdir(parents=True)
        (root / "workflow/active/demo/CONTEXT.md").write_text("# Build Stage\n", encoding="utf-8")
        (root / "input.txt").write_text("input\n", encoding="utf-8")
        (root / "workflow/active/demo/state.json").write_text(
            json.dumps({
                "schema_version": 1,
                "workflow_id": "demo",
                "title": "Demo Workflow",
                "status": "active",
                "active_stage": "01-build",
                "stages": [{
                    "id": "01-build",
                    "status": "active",
                    "context": "workflow/active/demo/CONTEXT.md",
                    "depends_on_stages": [],
                    "depends_on": [{"path": "input.txt", "blob": None}],
                    "outputs": ["output.txt"]
                }]
            }),
            encoding="utf-8",
        )
        (root / "decisions").mkdir()
        (root / "decisions/0001-choice.md").write_text("# Decision: Use Demo\n", encoding="utf-8")
        return temp, root

    def test_audit_builds_graph_from_existing_folder_state(self):
        temp, root = self.make_repo()
        try:
            report = audit_repository(root)
            ids = {node["id"] for node in report["graph"]["nodes"]}
            self.assertIn(f"project.{_slug(root.name)}", ids)
            self.assertIn("workflow.demo", ids)
            self.assertIn("stage.demo-01-build", ids)
            self.assertTrue(any(node["type"] == "decision" for node in report["graph"]["nodes"]))
            self.assertEqual(report["status"], "PASS")
        finally:
            temp.cleanup()

    def project_node(self, root: Path) -> dict:
        return next(node for node in audit_repository(root)["graph"]["nodes"] if node["type"] == "project")

    def test_project_identity_comes_from_context_repository_field(self):
        temp, root = self.make_repo()
        try:
            (root / "CONTEXT.md").write_text("Project: Demo\nRepository: Element-Bendr/My.Repo\n", encoding="utf-8")
            project = self.project_node(root)
            self.assertEqual(project["id"], "project.my-repo")
            self.assertEqual(project["attributes"]["repository"], "Element-Bendr/My.Repo")
            self.assertEqual(project["attributes"]["repository_name"], "My.Repo")
        finally:
            temp.cleanup()

    def test_project_identity_ignores_placeholder_and_falls_back_to_origin_remote(self):
        import subprocess
        temp, root = self.make_repo()
        try:
            (root / "CONTEXT.md").write_text("Repository: <replace-with-owner/repository>\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "remote", "add", "origin", "git@github.com:owner/remote-name.git"], cwd=root, check=True)
            self.assertEqual(self.project_node(root)["id"], "project.remote-name")
        finally:
            temp.cleanup()

    def test_project_identity_is_stable_across_checkout_directory_names(self):
        temp, root = self.make_repo()
        try:
            (root / "CONTEXT.md").write_text("Repository: owner/stable\n", encoding="utf-8")
            other = Path(temp.name) / "worktree-with-another-name"
            shutil.copytree(root, other)
            self.assertEqual(self.project_node(root)["id"], self.project_node(other)["id"])
        finally:
            temp.cleanup()

    def test_project_id_canonicalizes_boundary_punctuation(self):
        temp, root = self.make_repo(suffix="_")
        try:
            report = audit_repository(root)
            project = next(node for node in report["graph"]["nodes"] if node["type"] == "project")
            self.assertEqual(project["id"], f"project.{_slug(root.name)}")
            self.assertFalse(project["id"].endswith("_"))
        finally:
            temp.cleanup()

    def test_nested_docs_decisions_are_discovered(self):
        temp, root = self.make_repo()
        try:
            nested = root / "docs/decisions"
            nested.mkdir(parents=True)
            (nested / "0001-human-gate.md").write_text("# Decision: Human Gate\n", encoding="utf-8")
            report = audit_repository(root)
            decisions = [node for node in report["graph"]["nodes"] if node["type"] == "decision"]
            self.assertTrue(any(node["attributes"].get("path") == "docs/decisions/0001-human-gate.md" for node in decisions))
        finally:
            temp.cleanup()

    def test_audit_fingerprint_changes_when_control_input_changes(self):
        temp, root = self.make_repo()
        try:
            first = audit_repository(root)["input_fingerprint"]
            (root / "README.md").write_text("# Changed Demo Project\n", encoding="utf-8")
            second = audit_repository(root)["input_fingerprint"]
            self.assertNotEqual(first, second)
        finally:
            temp.cleanup()

    def test_unsafe_context_path_becomes_blocking_unresolved_without_escape_read(self):
        temp, root = self.make_repo()
        try:
            outside = root.parent / "icm-audit-outside-secret.md"
            outside.write_text("# SHOULD NOT BE READ\n", encoding="utf-8")
            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stages"][0]["context"] = "../icm-audit-outside-secret.md"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            report = audit_repository(root)
            self.assertEqual(report["status"], "WARN")
            self.assertTrue(any(node["type"] == "unresolved" and node["status"] == "blocking" for node in report["graph"]["nodes"]))
            self.assertFalse(any(node.get("title") == "SHOULD NOT BE READ" for node in report["graph"]["nodes"]))
            outside.unlink(missing_ok=True)
        finally:
            temp.cleanup()

    def test_symlinked_readme_escape_becomes_unresolved_without_reading_outside(self):
        temp, root = self.make_repo()
        try:
            outside = root.parent / "icm-outside-readme.md"
            outside.write_text("# SHOULD NOT BE READ\n", encoding="utf-8")
            (root / "README.md").unlink()
            try:
                (root / "README.md").symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            report = audit_repository(root)
            self.assertEqual(report["status"], "WARN")
            project = next(node for node in report["graph"]["nodes"] if node["type"] == "project")
            self.assertNotEqual(project["title"], "SHOULD NOT BE READ")
            self.assertTrue(any(
                node["type"] == "unresolved" and node["attributes"].get("path") == "README.md"
                for node in report["graph"]["nodes"]
            ))
            self.assertTrue(any(
                item.get("path") == "README.md" and item.get("kind") == "unsafe"
                for item in report["input_manifest"]
            ))
            outside.unlink(missing_ok=True)
        finally:
            temp.cleanup()

    def test_symlinked_decision_escape_becomes_unresolved_without_reading_outside(self):
        temp, root = self.make_repo()
        try:
            outside = root.parent / "icm-outside-decision.md"
            outside.write_text("# Decision: SHOULD NOT BE READ\n", encoding="utf-8")
            decision = root / "decisions/evil.md"
            try:
                decision.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            report = audit_repository(root)
            self.assertEqual(report["status"], "WARN")
            self.assertFalse(any(
                node.get("title") == "SHOULD NOT BE READ"
                for node in report["graph"]["nodes"]
            ))
            self.assertTrue(any(
                node["type"] == "unresolved" and node["attributes"].get("path") == "decisions/evil.md"
                for node in report["graph"]["nodes"]
            ))
            outside.unlink(missing_ok=True)
        finally:
            temp.cleanup()

    def test_symlinked_workflow_state_escape_becomes_unresolved_without_reading_outside(self):
        temp, root = self.make_repo()
        try:
            outside = root.parent / "icm-outside-state.json"
            outside.write_text(json.dumps({
                "schema_version": 1,
                "workflow_id": "outside",
                "title": "SHOULD NOT BE READ",
                "status": "active",
                "active_stage": "x",
                "stages": []
            }), encoding="utf-8")
            state_path = root / "workflow/active/demo/state.json"
            state_path.unlink()
            try:
                state_path.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            report = audit_repository(root)
            self.assertEqual(report["status"], "WARN")
            self.assertFalse(any(
                node.get("title") == "SHOULD NOT BE READ"
                for node in report["graph"]["nodes"]
            ))
            self.assertTrue(any(
                node["type"] == "unresolved" and node["attributes"].get("path") == "workflow/active/demo/state.json"
                for node in report["graph"]["nodes"]
            ))
            outside.unlink(missing_ok=True)
        finally:
            temp.cleanup()

    def test_missing_declared_dependency_becomes_unresolved(self):
        temp, root = self.make_repo()
        try:
            state_path = root / "workflow/active/demo/state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stages"][0]["depends_on"][0]["path"] = "missing.txt"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            report = audit_repository(root)
            self.assertTrue(report["unresolved"])
            self.assertEqual(report["status"], "WARN")
            self.assertTrue(any(node["type"] == "unresolved" for node in report["graph"]["nodes"]))
        finally:
            temp.cleanup()

    def test_audit_does_not_write_by_default(self):
        temp, root = self.make_repo()
        try:
            audit_repository(root)
            self.assertFalse((root / ".icm/audit/proposal.json").exists())
        finally:
            temp.cleanup()

    def test_write_proposal_is_explicit_and_deterministic(self):
        temp, root = self.make_repo()
        try:
            report = audit_repository(root)
            target = write_audit_proposal(root, report)
            before = target.read_bytes()
            target2 = write_audit_proposal(root, report)
            self.assertEqual(target, target2)
            self.assertEqual(before, target.read_bytes())
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
