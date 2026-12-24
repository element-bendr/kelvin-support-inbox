from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/icm"))
sys.path.insert(0, str(ROOT / "scripts"))

from candidate_publish import publish_candidate
from local_runner import RunnerPolicy, execute_task
from result_publish import GitHubClaimStore, GitHubControlPlane, publish_result
from reviewer_dispatch import (
    ReviewerPolicy,
    coordinator_action,
    publish_review,
    run_reviewer,
)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class FakeTransport:
    def __init__(self, remote_git_dir: Path):
        self.refs: dict[str, str] = {}
        self.files: dict[str, str] = {}
        self.counter = 1
        self.remote_git_dir = remote_git_dir

    def request(self, method: str, path: str, *, payload=None):
        if method == "POST" and path.endswith("/git/refs"):
            ref = payload["ref"]
            if ref in self.refs:
                return 422, {"message": "Reference already exists"}
            self.refs[ref] = payload["sha"]
            return 201, {"ref": ref, "object": {"sha": payload["sha"]}}
        if method == "GET" and "/git/ref/" in path:
            ref = "refs/" + path.split("/git/ref/", 1)[1]
            sha = self.refs.get(ref)
            if sha is None:
                probe = subprocess.run(
                    ["git", "--git-dir", str(self.remote_git_dir), "rev-parse", "--verify", ref],
                    capture_output=True,
                    text=True,
                )
                if probe.returncode == 0:
                    sha = probe.stdout.strip()
            if sha is None:
                return 404, {"message": "Not Found"}
            return 200, {"ref": ref, "object": {"sha": sha}}
        if method == "PUT" and "/contents/" in path:
            file_path = path.split("/contents/", 1)[1]
            if file_path in self.files:
                return 422, {"message": "sha wasn't supplied"}
            self.files[file_path] = base64.b64decode(payload["content"]).decode("utf-8")
            sha = f"{self.counter:040x}"
            self.counter += 1
            return 201, {"commit": {"sha": sha}}
        if method == "POST" and "/issues/" in path and path.endswith("/comments"):
            return 201, {"id": self.counter}
        raise AssertionError((method, path, payload))


def make_repo(tmp: Path, name: str) -> tuple[Path, str]:
    root = tmp / name
    root.mkdir()
    git(root, "init", "-q")
    git(root, "branch", "-M", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Stage06")
    shutil.copytree(ROOT / "schemas", root / "schemas")
    (root / "PROTECTED.md").write_text("do not touch\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    return root, git(root, "rev-parse", "HEAD")


def task(
    repository: str,
    task_id: str,
    base: str,
    write_paths: list[str],
    validation_id: str,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "record_type": "task",
        "task_id": task_id,
        "repository": repository,
        "workflow_id": "adoption-cert",
        "stage_id": "01-e2e",
        "base_sha": base,
        "trusted_ref": "refs/heads/main",
        "origin": {
            "kind": "same_repository_control",
            "ref": "refs/heads/main",
            "actor": "coordinator",
            "commit_sha": base,
        },
        "executor_profile": "bounded-implementation",
        "review_policy": "independent",
        "scope": ["Complete one bounded certification change."],
        "write_paths": write_paths,
        "protected_paths": ["PROTECTED.md"],
        "protected_refs": ["refs/heads/main"],
        "acceptance": [
            "Candidate is committed, validated, independently reviewed, and main remains unchanged."
        ],
        "validation": [validation_id],
        "stop_conditions": ["Protected state changes or validation fails."],
        "claim": {
            "strategy": "atomic_git_ref",
            "ref_prefix": "refs/heads/icm/claims/",
            "allow_force_update": False,
            "stale_takeover": "coordinator_authorized_only",
        },
    }


def executor_code() -> str:
    return (
        "import json,pathlib,subprocess,sys; "
        "c=json.load(open(sys.argv[1])); "
        "w=pathlib.Path(c['execution']['worktree']); "
        "p=w/sys.argv[2]; p.parent.mkdir(parents=True,exist_ok=True); "
        "p.write_text(sys.argv[3]); "
        "subprocess.run(['git','-C',str(w),'add',sys.argv[2]],check=True); "
        "subprocess.run(['git','-C',str(w),'commit','-m','bounded executor change'],"
        "check=True,stdout=subprocess.DEVNULL)"
    )


def reviewer_policy(tmp: Path) -> ReviewerPolicy:
    decision = json.dumps(
        {
            "verdict": "pass",
            "findings": [],
            "required_fixes": [],
            "validation_summary": "Independent exact-candidate review passed.",
        }
    )
    code = "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])"
    return ReviewerPolicy(
        {
            "independent-review": (
                sys.executable,
                "-c",
                code,
                "{review_output}",
                decision,
            )
        },
        tmp / "reviews",
        tmp / "review-state",
        frozenset(),
        60,
    )


class AdoptionE2E(unittest.TestCase):
    def run_shape(
        self,
        shape: str,
        relpath: str,
        content: str,
        validation_code: str,
    ) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, base = make_repo(tmp, "repo")
            repository = f"element-bendr/cert-{shape}"
            task_id = f"cert-{shape}-001"
            write_root = relpath.rsplit("/", 1)[0] + "/**" if "/" in relpath else relpath
            record = task(
                repository,
                task_id,
                base,
                [write_root],
                f"{shape}-validation",
            )
            exec_cmd = (
                sys.executable,
                "-c",
                executor_code(),
                "{task_file}",
                relpath,
                content,
            )
            val_cmd = (
                sys.executable,
                "-c",
                validation_code,
                "{worktree}",
            )
            policy = RunnerPolicy(
                repository,
                frozenset({"refs/heads/main"}),
                {"bounded-implementation": exec_cmd},
                {f"{shape}-validation": val_cmd},
                tmp / "worktrees",
                tmp / "runner-state",
                60,
            )
            remote = tmp / "remote.git"
            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
            git(repo, "remote", "add", "origin", f"https://github.com/{repository}.git")
            git(repo, "remote", "set-url", "--push", "origin", str(remote))
            transport = FakeTransport(remote)
            plane = GitHubControlPlane(repository, transport)
            main_before = git(repo, "rev-parse", "refs/heads/main")
            outcome = execute_task(
                repo,
                record,
                policy,
                trusted_ref_sha=base,
                claim_store=GitHubClaimStore(plane),
            )
            self.assertEqual(git(repo, "rev-parse", "refs/heads/main"), main_before)
            receipt = tmp / "runner-state/outcomes" / f"{task_id}.json"
            self.assertTrue(receipt.is_file())

            candidate_ref = publish_candidate(
                repo,
                plane,
                repository=repository,
                task_id=task_id,
                base_sha=base,
                candidate_sha=outcome["candidate_sha"],
            )
            outcome = dict(outcome)
            outcome["candidate_ref"] = candidate_ref

            published = publish_result(
                repo,
                plane,
                record,
                outcome,
                executor_identity="runner/cert:executor",
                branch_ref="refs/heads/main",
            )
            result = published["result"]
            review = run_reviewer(
                repo,
                record,
                result,
                reviewer_policy(tmp),
                reviewer_profile="independent-review",
                reviewer_identity="runner/cert:reviewer",
            )
            self.assertEqual(review["verdict"], "pass")
            self.assertEqual(coordinator_action(review), "complete_task")
            publish_review(
                plane,
                record,
                review,
                branch_ref="refs/heads/main",
            )
            self.assertIn(
                f"workflow/local-execution/results/{task_id}.json",
                transport.files,
            )
            self.assertIn(
                f"workflow/local-execution/reviews/{task_id}.json",
                transport.files,
            )

    def test_static_content_repository(self):
        code = (
            "import pathlib,sys; "
            "p=pathlib.Path(sys.argv[1])/'content/article.md'; "
            "assert p.read_text()=='# Certified content\\n'"
        )
        self.run_shape(
            "static",
            "content/article.md",
            "# Certified content\n",
            code,
        )

    def test_application_repository_contract(self):
        html = (
            '<!doctype html><html><head><title>Stage 06 App</title></head>'
            '<body><main id="status">certified</main></body></html>'
        )
        code = (
            "import pathlib,sys; "
            "html=(pathlib.Path(sys.argv[1])/'app/index.html').read_text(); "
            "assert '<title>Stage 06 App</title>' in html and "
            "'id=\"status\">certified' in html"
        )
        self.run_shape("app", "app/index.html", html, code)

    def test_agent_system_staged_workflow_repository(self):
        payload = json.dumps(
            {"status": "complete", "evidence": ["bounded", "reviewed"]}
        ) + "\n"
        code = (
            "import json,pathlib,sys; "
            "p=pathlib.Path(sys.argv[1])/"
            "'workflow/active/demo/output/result.json'; "
            "v=json.loads(p.read_text()); "
            "assert v['status']=='complete' and "
            "v['evidence']==['bounded','reviewed']"
        )
        self.run_shape(
            "agent",
            "workflow/active/demo/output/result.json",
            payload,
            code,
        )


if __name__ == "__main__":
    unittest.main()
