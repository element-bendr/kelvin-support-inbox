from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_adopt import AdoptError, adopt, plan_adoption, runtime_files


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    (path / "main.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(path), "-c", "user.email=t@example.invalid", "-c", "user.name=t",
         "commit", "-qm", "init"],
        check=True,
    )
    return path


def _icm(target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(target / "scripts" / "icm.py"), "--json", *args],
        cwd=target, capture_output=True, text=True, check=False, timeout=60,
    )


class IcmAdoptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_runtime_includes_graph_schema_contract_and_workflow_skeleton(self):
        files = runtime_files()
        self.assertIn(".icm/schema/graph.schema.json", files)
        self.assertIn("scripts/icm.py", files)
        self.assertNotIn("workflow/index.json", files)
        self.assertFalse(any("__pycache__" in name or name.endswith(".pyc") for name in files))

    def test_dry_run_writes_nothing(self):
        target = _git_repo(self.tmp / "child")
        result = adopt(target)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["written"], [])
        self.assertFalse((target / "scripts").exists())

    def test_adopted_repository_audits_inits_and_validates(self):
        target = _git_repo(self.tmp / "child with spaces")
        result = adopt(target, write=True)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(sorted(result["written"]), sorted(result["create"]))
        for step in (("audit",), ("init", "--write"), ("validate",)):
            proc = _icm(target, *step)
            self.assertEqual(proc.returncode, 0, f"{step}: {proc.stdout}{proc.stderr}")
        report = json.loads(_icm(target, "validate").stdout)
        # The seeded sample stage reads ../../CONTEXT.md (ICM Layer 1); a
        # repository without one gets exactly that open warning.
        self.assertEqual(report["status"], "WARN", report)
        self.assertEqual([item["code"] for item in report["diagnostics"]], ["graph.unresolved"], report)
        (target / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
        _icm(target, "refresh", "--write")
        self.assertEqual(json.loads(_icm(target, "validate").stdout)["status"], "PASS")
        again = adopt(target)
        self.assertEqual(again["status"], "READY")
        self.assertEqual(again["create"], [])

    def test_differing_existing_file_blocks_and_is_not_overwritten(self):
        target = _git_repo(self.tmp / "child")
        (target / "scripts").mkdir()
        (target / "scripts" / "icm.py").write_text("# local tool\n", encoding="utf-8")
        result = adopt(target, write=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("scripts/icm.py", result["conflicts"])
        self.assertEqual(result["written"], [])
        self.assertEqual((target / "scripts" / "icm.py").read_text(encoding="utf-8"), "# local tool\n")

    def test_seed_files_are_created_once_and_never_conflict(self):
        target = _git_repo(self.tmp / "child")
        self.assertIn("workflow/index.json", adopt(target)["create"])
        (target / "workflow").mkdir()
        (target / "workflow" / "index.json").write_text('{"schema_version": 1, "primary": "mine"}\n', encoding="utf-8")
        result = adopt(target, write=True)
        self.assertEqual(result["status"], "READY")
        self.assertNotIn("workflow/index.json", result["written"])
        self.assertIn('"mine"', (target / "workflow" / "index.json").read_text(encoding="utf-8"))

    def test_icm_scaffold_is_seeded_into_a_bare_repository(self):
        target = _git_repo(self.tmp / "child")
        result = adopt(target, write=True)
        for path in ("CLAUDE.md", "stages/01-intake/CONTEXT.md", "stages/01-intake/output/.gitkeep",
                     "shared/.gitkeep", "skills/.gitkeep", "docs/icm-conventions.md"):
            self.assertIn(path, result["written"])
            self.assertTrue((target / path).is_file(), path)

    def test_icm_scaffold_never_touches_existing_claude_md_or_stages(self):
        target = _git_repo(self.tmp / "child")
        (target / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
        (target / "stages/01-research").mkdir(parents=True)
        (target / "stages/01-research/CONTEXT.md").write_text("# Research\n", encoding="utf-8")
        (target / "shared").mkdir()
        (target / "shared/brand.md").write_text("# Brand\n", encoding="utf-8")
        result = adopt(target, write=True)
        self.assertEqual(result["status"], "READY")
        self.assertEqual((target / "CLAUDE.md").read_text(encoding="utf-8"), "# mine\n")
        self.assertFalse((target / "stages/01-intake").exists())
        self.assertFalse((target / "shared/.gitkeep").exists())
        self.assertTrue((target / "skills/.gitkeep").is_file())

    def _commit_all(self, target: Path) -> None:
        subprocess.run(["git", "-C", str(target), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(target), "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                        "commit", "-qm", "local"], check=True)

    def test_upgrade_replaces_committed_runtime_file(self):
        target = _git_repo(self.tmp / "child")
        adopt(target, write=True)
        stale = target / "scripts" / "icm_graph_store.py"
        stale.write_text("# older icm\n", encoding="utf-8")
        self._commit_all(target)
        self.assertEqual(adopt(target, write=True)["status"], "BLOCKED")
        result = adopt(target, write=True, upgrade=True)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["update"], ["scripts/icm_graph_store.py"])
        self.assertEqual(stale.read_bytes(), (REPO_ROOT / "scripts" / "icm_graph_store.py").read_bytes())

    def test_upgrade_refuses_uncommitted_runtime_file(self):
        target = _git_repo(self.tmp / "child")
        adopt(target, write=True)
        self._commit_all(target)
        stale = target / "scripts" / "icm_graph_store.py"
        stale.write_text("# local edit\n", encoding="utf-8")
        result = adopt(target, write=True, upgrade=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("tracked, clean" in blocker for blocker in result["blockers"]))
        self.assertEqual(stale.read_text(encoding="utf-8"), "# local edit\n")

    def test_symlinked_runtime_path_is_refused_and_target_untouched(self):
        target = _git_repo(self.tmp / "child")
        adopt(target, write=True)
        (target / "user-data.txt").write_text("precious\n", encoding="utf-8")
        link = target / "scripts" / "icm_graph_store.py"
        link.unlink()
        link.symlink_to(Path("..") / "user-data.txt")
        self._commit_all(target)
        with self.assertRaisesRegex(AdoptError, "symlinks"):
            adopt(target, write=True, upgrade=True)
        self.assertEqual((target / "user-data.txt").read_text(encoding="utf-8"), "precious\n")

    def test_upgrade_refuses_ignored_untracked_runtime_file(self):
        target = _git_repo(self.tmp / "child")
        (target / ".gitignore").write_text("scripts/icm_graph_store.py\n", encoding="utf-8")
        self._commit_all(target)
        (target / "scripts").mkdir()
        local = target / "scripts" / "icm_graph_store.py"
        local.write_text("# ignored local file\n", encoding="utf-8")
        result = adopt(target, write=True, upgrade=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(local.read_text(encoding="utf-8"), "# ignored local file\n")

    def test_upgrade_refuses_skip_worktree_runtime_file(self):
        target = _git_repo(self.tmp / "child")
        adopt(target, write=True)
        stale = target / "scripts" / "icm_graph_store.py"
        stale.write_text("# older icm\n", encoding="utf-8")
        self._commit_all(target)
        subprocess.run(["git", "-C", str(target), "update-index", "--skip-worktree",
                        "scripts/icm_graph_store.py"], check=True)
        stale.write_text("# hidden local edit\n", encoding="utf-8")
        result = adopt(target, write=True, upgrade=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(stale.read_text(encoding="utf-8"), "# hidden local edit\n")

    def test_uncommitted_deletion_of_runtime_file_is_not_undone(self):
        target = _git_repo(self.tmp / "child")
        adopt(target, write=True)
        self._commit_all(target)
        (target / "scripts" / "icm_graph_store.py").unlink()
        result = adopt(target, write=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("deletion/rename" in blocker for blocker in result["blockers"]))
        self.assertFalse((target / "scripts" / "icm_graph_store.py").exists())

    def test_complete_but_invalid_graph_store_blocks(self):
        target = _git_repo(self.tmp / "child")
        graph = target / ".icm" / "graph"
        graph.mkdir(parents=True)
        for name in ("nodes.jsonl", "edges.jsonl"):
            (graph / name).write_text("", encoding="utf-8")
        (graph / "schema-version.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(plan_adoption(target)["status"], "BLOCKED")

    def test_source_provenance_reports_dirty_runtime(self):
        source = self.tmp / "source"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(REPO_ROOT), str(source)], check=True)
        self.assertEqual(plan_adoption(_git_repo(self.tmp / "a"), source)["source_dirty"], [])
        # Running the tools writes ignored bytecode caches; they are not source changes.
        cache = source / "scripts" / "__pycache__"
        cache.mkdir()
        (cache / "icm_io.cpython-312.pyc").write_bytes(b"\0")
        self.assertEqual(plan_adoption(_git_repo(self.tmp / "a2"), source)["source_dirty"], [])
        with (source / "scripts" / "icm_io.py").open("a", encoding="utf-8") as fh:
            fh.write("# local change\n")
        result = plan_adoption(_git_repo(self.tmp / "b"), source)
        self.assertEqual(result["source_dirty"], ["scripts/icm_io.py"])
        head = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(result["source_commit"], head)

    def test_foreign_graph_store_blocks(self):
        target = _git_repo(self.tmp / "child")
        graph = target / ".icm" / "graph"
        graph.mkdir(parents=True)
        (graph / "nodes.jsonl").write_text('{"id": "GR-00", "status": "done"}\n', encoding="utf-8")
        (graph / "tasks.json").write_text("{}\n", encoding="utf-8")
        result = plan_adoption(target)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("legacy-graph" in blocker for blocker in result["blockers"]))

    def test_empty_graph_directory_does_not_block(self):
        target = _git_repo(self.tmp / "child")
        (target / ".icm" / "graph").mkdir(parents=True)
        self.assertEqual(plan_adoption(target)["status"], "READY")

    def test_non_git_target_and_subdirectory_are_refused(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        with self.assertRaisesRegex(AdoptError, "not a Git repository"):
            plan_adoption(plain)
        target = _git_repo(self.tmp / "child")
        (target / "sub").mkdir()
        with self.assertRaisesRegex(AdoptError, "repository root"):
            plan_adoption(target / "sub")

    def test_cli_exit_codes(self):
        target = _git_repo(self.tmp / "child")
        script = REPO_ROOT / "scripts" / "icm_adopt.py"
        ready = subprocess.run([sys.executable, str(script), str(target), "--json"],
                               capture_output=True, text=True, check=False)
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertEqual(json.loads(ready.stdout)["status"], "READY")
        missing = subprocess.run([sys.executable, str(script), str(self.tmp / "nope")],
                                 capture_output=True, text=True, check=False)
        self.assertEqual(missing.returncode, 2)


if __name__ == "__main__":
    unittest.main()
