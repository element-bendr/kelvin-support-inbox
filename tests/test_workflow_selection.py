from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_selection import select_workflow, validate_index


class SelectionTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / "workflow/active").mkdir(parents=True)
        return temp, root

    def add(self, root, workflow_id, status="active"):
        folder = root / "workflow/active" / workflow_id
        folder.mkdir(parents=True)
        (folder / "state.json").write_text(json.dumps({
            "schema_version": 1,
            "workflow_id": workflow_id,
            "status": status,
        }), encoding="utf-8")

    def index(self, root, primary):
        (root / "workflow/index.json").write_text(json.dumps({
            "schema_version": 1,
            "primary": primary,
        }), encoding="utf-8")

    def test_single_active_is_inferred(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one")
            self.assertEqual(select_workflow(root), "one")
        finally:
            temp.cleanup()

    def test_explicit_override_selects_requested_active(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one")
            self.add(root, "two")
            self.index(root, "one")
            self.assertEqual(select_workflow(root, "two"), "two")
        finally:
            temp.cleanup()

    def test_multiple_active_without_primary_fails(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one")
            self.add(root, "two")
            with self.assertRaisesRegex(ValueError, "multiple active workflows require"):
                select_workflow(root)
        finally:
            temp.cleanup()

    def test_multiple_active_with_primary_passes(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one")
            self.add(root, "two")
            self.index(root, "two")
            self.assertEqual(select_workflow(root), "two")
        finally:
            temp.cleanup()

    def test_invalid_primary_fails_closed(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one")
            self.index(root, "missing")
            self.assertTrue(validate_index(root))
            with self.assertRaisesRegex(ValueError, "not active"):
                select_workflow(root)
        finally:
            temp.cleanup()

    def test_index_symlink_escape_fails_closed(self):
        temp, root = self.make_root()
        outside = tempfile.TemporaryDirectory()
        try:
            self.add(root, "one")
            p = Path(outside.name) / "index.json"
            p.write_text(json.dumps({"schema_version": 1, "primary": "one"}), encoding="utf-8")
            try:
                (root / "workflow/index.json").symlink_to(p)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            errors = validate_index(root)
            self.assertTrue(any("escapes repository root" in error for error in errors), errors)
        finally:
            outside.cleanup()
            temp.cleanup()

    def test_active_state_symlink_escape_fails_closed(self):
        temp, root = self.make_root()
        outside = tempfile.TemporaryDirectory()
        try:
            folder = root / "workflow/active/one"
            folder.mkdir(parents=True)
            p = Path(outside.name) / "state.json"
            p.write_text(json.dumps({
                "schema_version": 1,
                "workflow_id": "one",
                "status": "active",
            }), encoding="utf-8")
            try:
                (folder / "state.json").symlink_to(p)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            errors = validate_index(root)
            self.assertTrue(any("escapes repository root" in error for error in errors), errors)
        finally:
            outside.cleanup()
            temp.cleanup()

    def test_explicit_inactive_fails(self):
        temp, root = self.make_root()
        try:
            self.add(root, "one", status="completed")
            with self.assertRaisesRegex(ValueError, "not active"):
                select_workflow(root, "one")
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
