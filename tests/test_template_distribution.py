from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fill_placeholders(text: str) -> str:
    """Replace placeholders outside inline code, as a person adopting the template would."""
    parts = re.split(r"(`[^`\n]*`)", text)
    return "".join(part if part.startswith("`") else re.sub(r"<[^>\n]+>", "none", part) for part in parts)


def is_canonical_template() -> bool:
    readme = ROOT / "README.md"
    return readme.is_file() and bool(re.search(r"^# ICM Repo Template\s*$", readme.read_text(encoding="utf-8"), flags=re.MULTILINE))


@unittest.skipUnless(is_canonical_template(), "checks the canonical template's distributable payload")
class TemplateDistributionTests(unittest.TestCase):
    def test_tracked_template_has_no_maintainer_workflows_or_decisions(self):
        index = json.loads((ROOT / "workflow/index.json").read_text(encoding="utf-8"))
        self.assertEqual(index, {"schema_version": 1, "primary": None})
        for segment in ("active", "completed"):
            self.assertEqual(list((ROOT / "workflow" / segment).rglob("state.json")), [])
        self.assertEqual(list((ROOT / "decisions").glob("2026-*.md")), [])
        self.assertEqual(list((ROOT / "docs/icm-graph-compiler/certification").glob("*.md")), [])

    def test_fresh_child_bootstrap_and_strict_status(self):
        with tempfile.TemporaryDirectory() as directory:
            child = Path(directory) / "fresh-child"
            base_ignore = shutil.ignore_patterns(".git", "__pycache__", ".icm-local", "*.pyc")

            def ignore(directory: str, names: list[str]) -> set[str]:
                ignored = set(base_ignore(directory, names))
                # A child repository runs this test after committing its own
                # graph; the fresh-child simulation must start from zero.
                if Path(directory).resolve() == (ROOT / ".icm").resolve():
                    ignored |= {"graph", "state", "generated"} & set(names)
                return ignored

            shutil.copytree(ROOT, child, ignore=ignore)
            (child / "README.md").write_text("# Fresh Child\n\nProduction smoke-test repository.\n", encoding="utf-8")
            context_file = child / "CONTEXT.md"
            context = context_file.read_text(encoding="utf-8")
            substitutions = {
                "Project:": "Project: Fresh Child",
                "Repository:": "Repository: example/fresh-child",
                "Purpose:": "Purpose: Verify distributable ICM baseline",
                "Repository class:": "Repository class: production-system",
                "Risk tier:": "Risk tier: high",
                "Runtime/dependency role:": "Runtime/dependency role: standalone",
                "CI policy:": "CI policy: required",
            }
            for label, replacement in substitutions.items():
                context = re.sub(r"^" + re.escape(label) + r".*$", replacement, context, flags=re.MULTILINE)
            context_file.write_text(fill_placeholders(context), encoding="utf-8")

            handoff_file = child / "HANDOFF.md"
            handoff = handoff_file.read_text(encoding="utf-8")
            handoff = handoff.replace(
                "<replace-with-read-only-audit | implementation | certification | research>",
                "implementation",
            )
            handoff = re.sub(r"^- template source:.*$", "- template source: 2.1.0", handoff, flags=re.MULTILINE)
            handoff_file.write_text(fill_placeholders(handoff), encoding="utf-8")

            canonical_ci = child / ".github/workflows/template-self-test.yml"
            canonical_ci.unlink(missing_ok=True)
            child_ci = child / ".github/workflows/context-integrity.yml"
            shutil.copyfile(child / "templates/icm/.github/workflows/context-integrity.yml", child_ci)

            git = ["git", "-c", "user.name=ICM Test", "-c", "user.email=icm-test@example.invalid", "-c", "commit.gpgsign=false"]

            def run(*command: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(list(command), cwd=child, capture_output=True, text=True, check=False, timeout=60)

            for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "bootstrap"]):
                subprocess.run([*git, *command], cwd=child, check=True, capture_output=True, timeout=20)

            # From zero, bootstrap reports the missing graph and nothing else.
            proc = run(sys.executable, "scripts/bootstrap_check.py")
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertEqual(
                [line for line in proc.stdout.splitlines() if line.startswith("- ")],
                [line for line in proc.stdout.splitlines() if line.startswith("- ICM graph:")],
                proc.stdout,
            )

            # The agent context entrypoint builds the graph and installs the
            # pre-commit hook with no manual step.
            proc = run(sys.executable, "scripts/icm.py", "--json", "context", "--compact")
            self.assertEqual(proc.returncode, 0, f"context: {proc.stdout}\n{proc.stderr}")
            self.assertEqual(json.loads(proc.stdout)["status"], "PASS")
            self.assertTrue((child / ".icm/graph/nodes.jsonl").is_file())

            for command in (
                ["bootstrap_check.py"],
                ["workflow_check.py"],
                ["workflow_status.py", "--strict"],
            ):
                proc = run(sys.executable, f"scripts/{command[0]}", *command[1:])
                self.assertEqual(proc.returncode, 0, f"{command}: {proc.stdout}\n{proc.stderr}")
            self.assertFalse(list((child / "workflow/active").glob("*/state.json")))

            # The hook stages the graph on commit and rebuilds it on later edits.
            # Only the edited file is staged; the hook must add .icm/ itself.
            for message, edit in (("edit readme", "README.md"), ("edit context", "CONTEXT.md")):
                with (child / edit).open("a", encoding="utf-8") as handle:
                    handle.write("\nEdited after bootstrap.\n")
                subprocess.run([*git, "add", edit], cwd=child, check=True, timeout=20)
                proc = run(*git, "commit", "-q", "-m", message)
                self.assertEqual(proc.returncode, 0, f"commit {message}: {proc.stdout}\n{proc.stderr}")
                self.assertEqual(run("git", "status", "--porcelain").stdout, "", message)
                for args in (["validate"], ["--json", "context", "--compact", "--no-sync"]):
                    proc = run(sys.executable, "scripts/icm.py", *args)
                    self.assertEqual(proc.returncode, 0, f"icm {args} after {message}: {proc.stdout}\n{proc.stderr}")

            # A commit from a differently named worktree keeps the project identity.
            def project_id(repo: Path) -> str:
                for line in (repo / ".icm/graph/nodes.jsonl").read_text(encoding="utf-8").splitlines():
                    node = json.loads(line)
                    if node["type"] == "project":
                        return node["id"]
                raise AssertionError("no project node")

            self.assertEqual(project_id(child), "project.fresh-child")
            worktree = Path(directory) / "another-checkout-name"
            subprocess.run([*git, "worktree", "add", "-q", str(worktree), "-b", "feature"], cwd=child, check=True, timeout=20)
            with (worktree / "HANDOFF.md").open("a", encoding="utf-8") as handle:
                handle.write("\nEdited in a worktree.\n")
            subprocess.run([*git, "add", "HANDOFF.md"], cwd=worktree, check=True, timeout=20)
            proc = subprocess.run([*git, "commit", "-q", "-m", "worktree edit"], cwd=worktree, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(project_id(worktree), "project.fresh-child")
            proc = subprocess.run([sys.executable, "scripts/icm.py", "validate"], cwd=worktree, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout)
