from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import icm_sync
from icm_validate import validate_repository

GIT = ["git", "-c", "user.name=ICM Test", "-c", "user.email=icm-test@example.invalid", "-c", "commit.gpgsign=false"]


class ICMSyncTests(unittest.TestCase):
    def make_repo(self, remote: str | None = None) -> tuple[tempfile.TemporaryDirectory, Path]:
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name) / "child"
        root.mkdir()
        shutil.copytree(ROOT / ".icm/schema", root / ".icm/schema")
        (root / "README.md").write_text("# Child\n\nDemo.\n", encoding="utf-8")
        subprocess.run([*GIT, "init", "-q"], cwd=root, check=True)
        if remote:
            subprocess.run([*GIT, "remote", "add", "origin", remote], cwd=root, check=True)
        return temp, root

    def hooks_dir(self, root: Path) -> Path:
        out = subprocess.run(["git", "rev-parse", "--git-path", "hooks"], cwd=root, check=True, capture_output=True, text=True)
        return (root / out.stdout.strip()).resolve()

    def test_initializes_missing_graph_and_installs_hook(self):
        temp, root = self.make_repo()
        with temp:
            result = icm_sync.sync_graph(root)
            self.assertEqual(result["action"], "init")
            self.assertEqual(validate_repository(root)["status"], "PASS")
            hook = self.hooks_dir(root) / "pre-commit"
            self.assertIn(icm_sync.HOOK_MARKER, hook.read_text(encoding="utf-8"))
            self.assertEqual(result["hook"], "installed")
            self.assertEqual(icm_sync.sync_graph(root)["action"], "fresh")

    def test_refreshes_stale_graph(self):
        temp, root = self.make_repo()
        with temp:
            icm_sync.sync_graph(root)
            (root / "README.md").write_text("# Child\n\nChanged.\n", encoding="utf-8")
            self.assertEqual(validate_repository(root)["status"], "FAIL")
            self.assertEqual(icm_sync.sync_graph(root)["action"], "refresh")
            self.assertEqual(validate_repository(root)["status"], "PASS")

    def test_existing_foreign_hook_is_never_overwritten(self):
        temp, root = self.make_repo()
        with temp:
            hook = self.hooks_dir(root) / "pre-commit"
            hook.parent.mkdir(parents=True, exist_ok=True)
            hook.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
            result = icm_sync.sync_graph(root)
            self.assertEqual(result["action"], "init")
            self.assertEqual(result["hook"], "skipped-existing")
            self.assertEqual(hook.read_text(encoding="utf-8"), "#!/bin/sh\necho mine\n")

    def test_canonical_template_repository_is_never_synced(self):
        for remote in (
            "https://github.com/element-bendr/icm-repo-template.git",
            "git@github.com:element-bendr/icm-repo-template",
        ):
            temp, root = self.make_repo(remote)
            with temp, self.subTest(remote=remote):
                self.assertEqual(icm_sync.sync_graph(root)["action"], "skipped-canonical-template")
                self.assertFalse((root / ".icm/graph").exists())
                self.assertFalse((self.hooks_dir(root) / "pre-commit").exists())

    def test_hand_edited_graph_is_not_overwritten(self):
        temp, root = self.make_repo()
        with temp:
            icm_sync.sync_graph(root)
            nodes = root / ".icm/graph/nodes.jsonl"
            nodes.write_text(nodes.read_text(encoding="utf-8").replace('"title":"Child"', '"title":"Edited"'), encoding="utf-8")
            (root / "README.md").write_text("# Child\n\nChanged.\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                icm_sync.sync_graph(root)
            self.assertIn('"title":"Edited"', nodes.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
