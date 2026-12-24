from __future__ import annotations

import io
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm import ICM_COMPILER_VERSION, _context, _handoff, _refresh, build_parser, find_repo_root, main, resolve_repo


class ICMCliFoundationTests(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / ".git").mkdir()
        (root / "nested/deeper").mkdir(parents=True)
        return temp, root

    def test_find_repo_root_from_nested_path(self):
        temp, root = self.make_repo()
        try:
            self.assertEqual(find_repo_root(root / "nested/deeper"), root)
        finally:
            temp.cleanup()

    def test_explicit_repo_is_validated(self):
        temp, root = self.make_repo()
        try:
            self.assertEqual(resolve_repo(str(root)), root)
            outside = root / "not-a-repo"
            outside.mkdir()
            with self.assertRaisesRegex(ValueError, "not an ICM/Git repository"):
                resolve_repo(str(outside))
        finally:
            temp.cleanup()

    def test_help_registers_core_commands(self):
        help_text = build_parser().format_help()
        for command in ("audit", "init", "refresh", "validate", "status", "handoff", "context"):
            self.assertIn(command, help_text)

    def test_version_is_stable(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(ICM_COMPILER_VERSION, "1.0.0")
        self.assertEqual(output.getvalue().strip(), "icm graph-compiler 1.0.0")

    def test_validate_missing_graph_is_a_validation_failure_not_command_error(self):
        temp, root = self.make_repo()
        try:
            output = io.StringIO()
            error = io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                code = main(["--repo", str(root), "validate"])
            self.assertEqual(code, 1)
            self.assertIn("ICM VALIDATE: FAIL", output.getvalue())
            self.assertIn("graph.missing", output.getvalue())
            self.assertEqual(error.getvalue(), "")
        finally:
            temp.cleanup()

    def test_handoff_write_uses_atomic_persistence(self):
        temp, root = self.make_repo()
        try:
            args = Namespace(repo_root=root, write=True, json=False)
            output = io.StringIO()
            with patch("icm.render_handoff", return_value="handoff\n"):
                with patch("icm.atomic_write_text") as writer:
                    with redirect_stdout(output):
                        code = _handoff(args)
            self.assertEqual(code, 0)
            writer.assert_called_once_with(root / ".icm/generated/HANDOFF.md", "handoff\n")
        finally:
            temp.cleanup()

    def test_refresh_cli_is_dry_run_by_default(self):
        temp, root = self.make_repo()
        try:
            args = Namespace(repo_root=root, write=False, json=False)
            output = io.StringIO()
            with patch("icm.refresh_repository", return_value={
                "status": "PASS",
                "changes": ["x"],
                "written": [],
                "graph_changed": True,
                "recovery_mode": False,
                "already_fresh": False,
            }) as refresh:
                with redirect_stdout(output):
                    code = _refresh(args)
            self.assertEqual(code, 0)
            refresh.assert_called_once_with(root, write=False)
            self.assertIn("ICM REFRESH: PASS (dry-run)", output.getvalue())
        finally:
            temp.cleanup()

    def test_context_cli_emits_manifest(self):
        temp, root = self.make_repo()
        try:
            args = Namespace(repo_root=root, subject="task.demo", compact=False, json=True)
            output = io.StringIO()
            manifest = {
                "status": "PASS",
                "subject": "task.demo",
                "repository": "owner/repo",
                "base_sha": "a" * 40,
                "budget": {"estimated_tokens_if_all_text_sources_loaded": 10},
                "items": [],
                "sources": [],
                "blocking_unresolved": [],
            }
            with patch("icm.build_context_manifest", return_value=manifest):
                with redirect_stdout(output):
                    code = _context(args)
            self.assertEqual(code, 0)
            self.assertIn('"subject": "task.demo"', output.getvalue())
        finally:
            temp.cleanup()

    def test_context_cli_compact_projection(self):
        temp, root = self.make_repo()
        try:
            args = Namespace(repo_root=root, subject="task.demo", compact=True, json=True)
            full = {
                "status": "PASS",
                "subject": "task.demo",
                "repository": "owner/repo",
                "base_sha": "a" * 40,
                "budget": {
                    "bootstrap_source_files": 0,
                    "bootstrap_source_bytes": 0,
                    "estimated_tokens_if_bootstrap_sources_loaded": 0,
                },
                "items": [],
                "bootstrap_sources": [],
                "blocking_unresolved": [],
                "graph_fingerprint": "b" * 64,
                "source_fingerprint": "c" * 64,
                "fresh": True,
                "schema_version": 1,
            }
            compact = dict(full)
            compact["budget"] = {
                **full["budget"],
                "compact_manifest_chars": 10,
                "estimated_compact_manifest_tokens": 3,
            }
            with (
                patch("icm.build_context_manifest", return_value=full),
                patch("icm.compact_context_manifest", return_value=compact),
            ):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = _context(args)
            self.assertEqual(code, 0)
            self.assertIn('"estimated_compact_manifest_tokens": 3', output.getvalue())
        finally:
            temp.cleanup()

    def test_compact_text_cli_uses_compact_fields_only(self):
        temp, root = self.make_repo()
        try:
            args = Namespace(repo_root=root, subject="task.demo", compact=True, json=False)
            compact = {
                "status": "PASS",
                "subject": "task.demo",
                "repository": "owner/repo",
                "base_sha": "a" * 40,
                "routes": {"bootstrap": {"task": {"active": ["task.demo"]}}},
                "bootstrap_sources": [{"path": "AGENTS.md", "sha256": "b" * 64}],
                "blocking_unresolved": [],
                "budget": {"estimated_compact_manifest_tokens": 33},
            }
            output = io.StringIO()
            with (
                patch("icm.build_context_manifest", return_value={"status": "PASS"}),
                patch("icm.compact_context_manifest", return_value=compact),
                redirect_stdout(output),
            ):
                self.assertEqual(_context(args), 0)
            rendered = output.getvalue()
            self.assertIn("route_groups=1", rendered)
            self.assertIn("bootstrap_sources=1", rendered)
            self.assertIn("estimated_compact_manifest_tokens=33", rendered)
        finally:
            temp.cleanup()

    def test_json_error_shape_is_machine_readable(self):
        temp, root = self.make_repo()
        try:
            error = io.StringIO()
            with redirect_stderr(error):
                code = main(["--json", "--repo", str(root / "missing"), "validate"])
            self.assertEqual(code, 2)
            self.assertIn('"status": "ERROR"', error.getvalue())
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
