from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_io import RepositoryPathError, atomic_write_text, safe_repo_path


class RepositoryPathTests(unittest.TestCase):
    def test_normal_repository_relative_path_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = root / ".icm/graph"
            self.assertEqual(safe_repo_path(root, ".icm/graph"), expected)

    def test_symlink_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            root = Path(tmp)
            outside = Path(outside_tmp)
            try:
                (root / ".icm").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            with self.assertRaisesRegex(RepositoryPathError, "escapes repository root"):
                safe_repo_path(root, ".icm/graph")


class AtomicWriteTests(unittest.TestCase):
    def test_atomic_write_creates_and_replaces_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.txt"
            atomic_write_text(path, "first\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "first\n")
            atomic_write_text(path, "second\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "second\n")
            self.assertEqual(list(path.parent.glob(f".{path.name}.*.tmp")), [])

    def test_failed_replace_preserves_existing_content_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.txt"
            path.write_text("stable\n", encoding="utf-8")
            with patch("icm_io.os.replace", side_effect=OSError("simulated replace failure")):
                with self.assertRaisesRegex(OSError, "simulated replace failure"):
                    atomic_write_text(path, "new\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "stable\n")
            self.assertEqual(list(path.parent.glob(f".{path.name}.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
