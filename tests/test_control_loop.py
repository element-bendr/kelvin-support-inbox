from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/icm"))
sys.path.insert(0, str(ROOT / "scripts"))

from control_loop import ControlLoopError, fetch_queued_task, run_once
from local_runner import RunnerPolicy
from result_publish import GitHubControlPlane
from reviewer_dispatch import ReviewerPolicy


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class Transport:
    def __init__(self, task: dict, base: str, remote_git_dir: Path):
        self.refs = {
            "refs/heads/main": base,
            "refs/heads/icm/control": "c" * 40,
        }
        self.files: dict[str, str] = {}
        self.task = task
        self.move_on_fetch = False
        self.calls = []
        self.counter = 1
        self.remote_git_dir = remote_git_dir

    def request(self, method: str, path: str, *, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET" and "/git/ref/" in path:
            ref = "refs/" + urllib.parse.unquote(path.split("/git/ref/", 1)[1])
            sha = self.refs.get(ref)
            if sha is None:
                probe = subprocess.run(
                    ["git", "--git-dir", str(self.remote_git_dir), "rev-parse", "--verify", ref],
                    capture_output=True,
                    text=True,
                )
                if probe.returncode == 0:
                    sha = probe.stdout.strip()
            return (404, {"message": "Not Found"}) if sha is None else (
                200,
                {"ref": ref, "object": {"sha": sha}},
            )
        if method == "GET" and "/contents/" in path:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            self.assert_exact_ref(query)
            if self.move_on_fetch:
                self.refs["refs/heads/icm/control"] = "d" * 40
            raw = json.dumps(self.task).encode("utf-8")
            return 200, {
                "content": base64.b64encode(raw).decode("ascii"),
                "encoding": "base64",
                "sha": "b" * 40,
            }
        if method == "POST" and path.endswith("/git/refs"):
            ref = payload["ref"]
            if ref in self.refs:
                return 422, {"message": "Reference already exists"}
            self.refs[ref] = payload["sha"]
            return 201, {"ref": ref, "object": {"sha": payload["sha"]}}
        if method == "PUT" and "/contents/" in path:
            file_path = urllib.parse.unquote(path.split("/contents/", 1)[1])
            if file_path in self.files:
                return 422, {"message": "sha wasn't supplied"}
            self.files[file_path] = base64.b64decode(payload["content"]).decode("utf-8")
            sha = f"{self.counter:040x}"
            self.counter += 1
            return 201, {"commit": {"sha": sha}}
        if method == "POST" and "/issues/" in path:
            return 201, {"id": 99}
        raise AssertionError((method, path, payload))

    @staticmethod
    def assert_exact_ref(query: dict[str, list[str]]) -> None:
        if query.get("ref") != ["c" * 40]:
            raise AssertionError(query)


def setup_repo(tmp: Path) -> tuple[Path, str, Path]:
    root = tmp / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "branch", "-M", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    shutil.copytree(ROOT / "schemas", root / "schemas")
    (root / "src").mkdir()
    (root / "src/base.txt").write_text("base\n", encoding="utf-8")
    (root / "PROTECTED.md").write_text("safe\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    remote = tmp / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    git(root, "remote", "add", "origin", "https://github.com/element-bendr/control-loop-fixture.git")
    git(root, "remote", "set-url", "--push", "origin", str(remote))
    return root, git(root, "rev-parse", "HEAD"), remote


def make_task(base: str) -> dict:
    return {
        "schema_version": 1,
        "record_type": "task",
        "task_id": "control-loop-001",
        "repository": "element-bendr/control-loop-fixture",
        "workflow_id": "control-loop-cert",
        "stage_id": "01-e2e",
        "base_sha": base,
        "trusted_ref": "refs/heads/main",
        "origin": {
            "kind": "same_repository_control",
            "ref": "refs/heads/icm/control",
            "actor": "coordinator",
            "commit_sha": base,
        },
        "executor_profile": "bounded-implementation",
        "review_policy": "independent",
        "scope": ["write bounded file"],
        "write_paths": ["src/**"],
        "protected_paths": ["PROTECTED.md"],
        "protected_refs": ["refs/heads/main"],
        "acceptance": ["end to end pass"],
        "validation": ["unit"],
        "stop_conditions": ["protected change"],
        "claim": {
            "strategy": "atomic_git_ref",
            "ref_prefix": "refs/heads/icm/claims/",
            "allow_force_update": False,
            "stale_takeover": "coordinator_authorized_only",
        },
    }


class ControlLoopTests(unittest.TestCase):
    def test_exact_control_head_fetch_and_full_loop(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, base, remote = setup_repo(tmp)
            task = make_task(base)
            transport = Transport(task, base, remote)
            plane = GitHubControlPlane(task["repository"], transport)
            exec_code = (
                "import json,os,pathlib,subprocess,sys; "
                "assert 'GITHUB_TOKEN' not in os.environ; "
                "c=json.load(open(sys.argv[1])); "
                "w=pathlib.Path(c['execution']['worktree']); "
                "p=w/'src/done.txt'; p.write_text('done\\n'); "
                "subprocess.run(['git','-C',str(w),'add','src/done.txt'],check=True); "
                "subprocess.run(['git','-C',str(w),'commit','-qm','done'],check=True)"
            )
            policy = RunnerPolicy(
                task["repository"],
                frozenset({"refs/heads/icm/control"}),
                {
                    "bounded-implementation": (
                        sys.executable,
                        "-c",
                        exec_code,
                        "{task_file}",
                    )
                },
                {
                    "unit": (
                        sys.executable,
                        "-c",
                        "import os; from pathlib import Path; "
                        "assert 'GITHUB_TOKEN' not in os.environ; "
                        "assert Path('src/done.txt').read_text()=='done\\n'",
                    )
                },
                tmp / "worktrees",
                tmp / "state",
                30,
            )
            decision = json.dumps(
                {
                    "verdict": "pass",
                    "findings": [],
                    "required_fixes": [],
                    "validation_summary": "pass",
                }
            )
            reviewer = ReviewerPolicy(
                {
                    "independent-review": (
                        sys.executable,
                        "-c",
                        "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])",
                        "{review_output}",
                        decision,
                    )
                },
                tmp / "reviews",
                tmp / "review-state",
                frozenset(),
                30,
            )
            old_token = os.environ.get("GITHUB_TOKEN")
            os.environ["GITHUB_TOKEN"] = "should-not-leak"
            try:
                out = run_once(
                    repo,
                    plane,
                    task["task_id"],
                    "refs/heads/icm/control",
                    policy,
                    reviewer,
                    executor_identity="runner:executor",
                    reviewer_profile="independent-review",
                    reviewer_identity="runner:reviewer",
                )
            finally:
                if old_token is None:
                    os.environ.pop("GITHUB_TOKEN", None)
                else:
                    os.environ["GITHUB_TOKEN"] = old_token

            self.assertEqual(out["source"]["source_head_sha"], "c" * 40)
            self.assertEqual(out["coordinator_action"], "complete_task")
            self.assertEqual(
                out["candidate_ref"],
                "refs/heads/icm/candidates/control-loop-001",
            )
            self.assertEqual(
                git(remote, "rev-parse", "refs/heads/icm/candidates/control-loop-001"),
                out["result"]["candidate_sha"],
            )
            self.assertEqual(git(repo, "rev-parse", "main"), base)
            outcome_file = tmp / "state/outcomes/control-loop-001.json"
            self.assertTrue(outcome_file.is_file())
            self.assertEqual(
                json.loads(outcome_file.read_text())["candidate_sha"],
                out["result"]["candidate_sha"],
            )
            self.assertIn(
                "workflow/local-execution/results/control-loop-001.json",
                transport.files,
            )
            self.assertIn(
                "workflow/local-execution/reviews/control-loop-001.json",
                transport.files,
            )
            with self.assertRaises(ControlLoopError):
                run_once(
                    repo,
                    plane,
                    task["task_id"],
                    "refs/heads/icm/control",
                    policy,
                    reviewer,
                    executor_identity="runner:executor",
                    reviewer_profile="independent-review",
                    reviewer_identity="runner:reviewer",
                )

    def test_control_ref_move_during_fetch_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _, base, remote = setup_repo(tmp)
            task = make_task(base)
            transport = Transport(task, base, remote)
            transport.move_on_fetch = True
            plane = GitHubControlPlane(task["repository"], transport)
            with self.assertRaisesRegex(ControlLoopError, "moved during task fetch"):
                fetch_queued_task(
                    plane,
                    task["task_id"],
                    "refs/heads/icm/control",
                )


if __name__ == "__main__":
    unittest.main()
