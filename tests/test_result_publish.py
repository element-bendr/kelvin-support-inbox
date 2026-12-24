from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts/icm"))

from result_publish import (
    ClaimConflict,
    GitHubControlPlane,
    PublishError,
    build_result,
    publish_result,
    render_pr_comment,
)


class FakeTransport:
    def __init__(self):
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []
        self.refs: dict[str, str] = {}
        self.files: dict[str, str] = {}
        self.next_commit = "a" * 40

    def request(self, method: str, path: str, *, payload: dict[str, Any] | None = None):
        self.calls.append((method, path, payload))
        if method == "POST" and path.endswith("/git/refs"):
            assert payload is not None
            ref = payload["ref"]
            if ref in self.refs:
                return 422, {"message": "Reference already exists"}
            self.refs[ref] = payload["sha"]
            return 201, {"ref": ref, "object": {"sha": payload["sha"]}}
        if method == "GET" and "/git/ref/" in path:
            suffix = path.split("/git/ref/", 1)[1]
            ref = "refs/" + suffix
            if ref not in self.refs:
                return 404, {"message": "Not Found"}
            return 200, {"ref": ref, "object": {"sha": self.refs[ref]}}
        if method == "PUT" and "/contents/" in path:
            assert payload is not None
            file_path = path.split("/contents/", 1)[1]
            if file_path in self.files:
                return 422, {"message": "sha wasn't supplied"}
            self.files[file_path] = base64.b64decode(payload["content"]).decode("utf-8")
            return 201, {"commit": {"sha": self.next_commit}}
        if method == "POST" and "/issues/" in path and path.endswith("/comments"):
            return 201, {"id": 1234}
        raise AssertionError((method, path, payload))


def task() -> dict[str, Any]:
    return json.loads((REPO_ROOT / "tests/fixtures/local-execution/valid/task.json").read_text())


def outcome() -> dict[str, Any]:
    t = task()
    return {
        "task_id": t["task_id"],
        "base_sha": t["base_sha"],
        "candidate_sha": "3" * 40,
        "candidate_ref": f"refs/heads/icm/candidates/{t['task_id']}",
        "claim_ref": f"refs/heads/icm/claims/{t['task_id']}",
        "branch": f"icm/run/{t['task_id']}",
        "worktree": f"/tmp/worktrees/{t['task_id']}",
        "changed_paths": ["schemas/icm-task.schema.json"],
        "protected_state": "unchanged",
        "validation": [
            {"id": "schema-contracts", "status": "pass", "returncode": 0, "summary": "exit=0"},
            {"id": "unit-tests", "status": "pass", "returncode": 0, "summary": "exit=0"},
        ],
    }


class ResultPublishTests(unittest.TestCase):
    def test_remote_claim_is_atomic_create_only(self):
        transport = FakeTransport()
        plane = GitHubControlPlane("element-bendr/example", transport)
        ref = plane.create_claim("stage02-schema-contract", "1" * 40)
        self.assertEqual(ref, "refs/heads/icm/claims/stage02-schema-contract")
        with self.assertRaises(ClaimConflict):
            plane.create_claim("stage02-schema-contract", "1" * 40)

    def test_result_builder_strips_non_schema_runner_details(self):
        result = build_result(REPO_ROOT, task(), outcome(), executor_identity="runner/local-01:executor/luna")
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["next_action"], "await_review")
        self.assertEqual(result["validation"][0], {"id": "schema-contracts", "status": "pass", "summary": "exit=0"})
        self.assertNotIn("returncode", result["validation"][0])

    def test_result_builder_rejects_skipped_or_missing_validation(self):
        skipped = outcome()
        skipped["validation"][0]["status"] = "skipped"
        with self.assertRaisesRegex(PublishError, "skipped validation"):
            build_result(REPO_ROOT, task(), skipped, executor_identity="runner/local-01:executor/luna")
        missing = outcome()
        missing["validation"].pop()
        with self.assertRaisesRegex(PublishError, "requested validation identifiers"):
            build_result(REPO_ROOT, task(), missing, executor_identity="runner/local-01:executor/luna")

    def test_result_builder_rejects_out_of_scope_paths(self):
        bad = outcome()
        bad["changed_paths"] = ["production/secret.txt"]
        with self.assertRaisesRegex(PublishError, "violate task scope"):
            build_result(REPO_ROOT, task(), bad, executor_identity="runner/local-01:executor/luna")

    def test_result_builder_rejects_failed_validation(self):
        bad = outcome()
        bad["validation"][0]["status"] = "fail"
        with self.assertRaisesRegex(PublishError, "failed validation"):
            build_result(REPO_ROOT, task(), bad, executor_identity="runner/local-01:executor/luna")

    def test_result_builder_rejects_protected_state_uncertainty(self):
        bad = outcome()
        bad["protected_state"] = "unknown"
        with self.assertRaisesRegex(PublishError, "unchanged protected state"):
            build_result(REPO_ROOT, task(), bad, executor_identity="runner/local-01:executor/luna")

    def test_publish_rejects_repository_or_control_branch_mismatch(self):
        transport = FakeTransport()
        wrong_repo = GitHubControlPlane("element-bendr/other", transport)
        with self.assertRaisesRegex(PublishError, "repository mismatch"):
            publish_result(
                REPO_ROOT,
                wrong_repo,
                task(),
                outcome(),
                executor_identity="runner/local-01:executor/luna",
                branch_ref=task()["origin"]["ref"],
            )
        plane = GitHubControlPlane(task()["repository"], transport)
        with self.assertRaisesRegex(PublishError, "origin control ref"):
            publish_result(
                REPO_ROOT,
                plane,
                task(),
                outcome(),
                executor_identity="runner/local-01:executor/luna",
                branch_ref="refs/heads/other-control",
            )

    def test_result_builder_rejects_candidate_ref_mismatch(self):
        bad = outcome()
        bad["candidate_ref"] = "refs/heads/icm/candidates/other-task"
        with self.assertRaisesRegex(PublishError, "candidate_ref mismatch"):
            build_result(REPO_ROOT, task(), bad, executor_identity="runner/local-01:executor/luna")

    def test_result_builder_rejects_claim_mismatch(self):
        bad = outcome()
        bad["claim_ref"] = "refs/heads/icm/claims/other-task"
        with self.assertRaisesRegex(PublishError, "claim_ref mismatch"):
            build_result(REPO_ROOT, task(), bad, executor_identity="runner/local-01:executor/luna")

    def test_publish_creates_immutable_result_and_optional_comment(self):
        transport = FakeTransport()
        plane = GitHubControlPlane("element-bendr/icm-repo-template", transport)
        published = publish_result(
            REPO_ROOT,
            plane,
            task(),
            outcome(),
            executor_identity="runner/local-01:executor/luna",
            branch_ref=task()["origin"]["ref"],
            pr_number=82,
        )
        self.assertEqual(published["commit_sha"], "a" * 40)
        self.assertEqual(published["comment_id"], 1234)
        self.assertIsNone(published["comment_error"])
        path = "workflow/local-execution/results/stage02-schema-contract.json"
        self.assertIn(path, transport.files)
        stored = json.loads(transport.files[path])
        self.assertEqual(stored["candidate_sha"], "3" * 40)
        self.assertEqual(
            stored["candidate_ref"],
            "refs/heads/icm/candidates/stage02-schema-contract",
        )
        with self.assertRaisesRegex(PublishError, "overwrite"):
            publish_result(
                REPO_ROOT,
                plane,
                task(),
                outcome(),
                executor_identity="runner/local-01:executor/luna",
                branch_ref=task()["origin"]["ref"],
            )

    def test_pr_comment_is_summary_only(self):
        result = build_result(REPO_ROOT, task(), outcome(), executor_identity="runner/local-01:executor/luna")
        comment = render_pr_comment(result)
        self.assertIn("Machine-readable repository result record is authoritative", comment)
        self.assertNotIn("stdout", comment)
        self.assertNotIn("stderr", comment)


if __name__ == "__main__":
    unittest.main()
