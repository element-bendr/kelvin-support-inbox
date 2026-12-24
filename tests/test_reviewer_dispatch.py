from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts/icm"))
sys.path.insert(0, str(REPO_ROOT / "tests"))

from result_publish import GitHubControlPlane
from reviewer_dispatch import (
    ReviewError,
    ReviewerPolicy,
    build_review,
    coordinator_action,
    prepare_review_worktree,
    publish_review,
    reviewer_environment,
    run_reviewer,
    validate_review_inputs,
)
from test_result_publish import FakeTransport, outcome, task


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def make_candidate_repo() -> tuple[tempfile.TemporaryDirectory, Path, dict[str, Any], dict[str, Any]]:
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name) / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "branch", "-M", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "schemas").mkdir()
    for name in ("icm-task.schema.json", "icm-result.schema.json", "icm-review.schema.json"):
        (root / "schemas" / name).write_text((REPO_ROOT / "schemas" / name).read_text(), encoding="utf-8")
    (root / "src").mkdir()
    (root / "src/base.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "src/result.txt").write_text("candidate\n", encoding="utf-8")
    git(root, "add", "src/result.txt")
    git(root, "commit", "-qm", "candidate")
    candidate = git(root, "rev-parse", "HEAD")

    t = task()
    t["repository"] = "element-bendr/example"
    t["base_sha"] = base
    t["origin"]["commit_sha"] = base
    r = outcome()
    r.update({
        "task_id": t["task_id"],
        "base_sha": base,
        "candidate_sha": candidate,
        "claim_ref": f"refs/heads/icm/claims/{t['task_id']}",
    })
    result = {
        "schema_version": 1,
        "record_type": "result",
        "task_id": t["task_id"],
        "repository": t["repository"],
        "workflow_id": t["workflow_id"],
        "stage_id": t["stage_id"],
        "base_sha": base,
        "candidate_sha": candidate,
        "candidate_ref": f"refs/heads/icm/candidates/{t['task_id']}",
        "claim_ref": r["claim_ref"],
        "executor_identity": "runner/local-01:executor/luna",
        "execution": {"branch": "icm/run/test", "worktree_id": "test"},
        "status": "pass",
        "changed_paths": ["src/result.txt"],
        "validation": [{"id": "unit-tests", "status": "pass", "summary": "exit=0"}],
        "protected_state": "unchanged",
        "blockers": [],
        "next_action": "await_review",
    }
    return temp, root, t, result


def decision(verdict: str = "pass") -> dict[str, Any]:
    if verdict == "pass":
        return {"verdict": "pass", "findings": [], "required_fixes": [], "validation_summary": "Independent checks passed."}
    if verdict == "fix_required":
        return {
            "verdict": "fix_required",
            "findings": [{"id": "bug", "severity": "error", "message": "Fix required.", "paths": ["src/result.txt"]}],
            "required_fixes": ["Repair src/result.txt."],
            "validation_summary": "Candidate does not satisfy acceptance.",
        }
    return {
        "verdict": "stop",
        "findings": [{"id": "scope", "severity": "blocker", "message": "Authority is ambiguous."}],
        "required_fixes": [],
        "validation_summary": "Escalation required.",
    }


class ReviewerDispatchTests(unittest.TestCase):
    def test_input_linkage_rejects_candidate_identity_mismatch(self):
        temp, root, t, result = make_candidate_repo()
        try:
            result["base_sha"] = "9" * 40
            errors = validate_review_inputs(root, t, result)
            self.assertTrue(any("base_sha" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_self_review_is_rejected(self):
        temp, root, t, result = make_candidate_repo()
        try:
            with self.assertRaisesRegex(ReviewError, "differ from executor"):
                build_review(
                    root,
                    t,
                    result,
                    decision(),
                    reviewer_profile="independent-review",
                    reviewer_identity=result["executor_identity"],
                )
        finally:
            temp.cleanup()

    def test_pass_review_cannot_hide_error_finding(self):
        temp, root, t, result = make_candidate_repo()
        try:
            bad = decision()
            bad["findings"] = [{"id": "bad", "severity": "error", "message": "Error."}]
            with self.assertRaisesRegex(ReviewError, "PASS review"):
                build_review(root, t, result, bad, reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
        finally:
            temp.cleanup()

    def test_fix_required_requires_actionable_fix(self):
        temp, root, t, result = make_candidate_repo()
        try:
            bad = decision("fix_required")
            bad["required_fixes"] = []
            with self.assertRaisesRegex(ReviewError, "must contain required fixes"):
                build_review(root, t, result, bad, reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
        finally:
            temp.cleanup()

    def test_stop_requires_blocker(self):
        temp, root, t, result = make_candidate_repo()
        try:
            bad = decision("stop")
            bad["findings"][0]["severity"] = "warning"
            with self.assertRaisesRegex(ReviewError, "blocker"):
                build_review(root, t, result, bad, reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
        finally:
            temp.cleanup()

    def test_review_worktree_is_detached_at_exact_candidate(self):
        temp, root, t, result = make_candidate_repo()
        try:
            wt = prepare_review_worktree(root, Path(temp.name) / "reviews", t["task_id"], result["candidate_sha"])
            self.assertEqual(git(wt, "rev-parse", "HEAD"), result["candidate_sha"])
            self.assertEqual(git(wt, "branch", "--show-current"), "")
        finally:
            temp.cleanup()

    def test_reviewer_mutation_fails_closed(self):
        temp, root, t, result = make_candidate_repo()
        try:
            code = "from pathlib import Path; Path('tampered.txt').write_text('x')"
            policy = ReviewerPolicy(
                reviewer_commands={"independent-review": (sys.executable, "-c", code)},
                review_root=Path(temp.name) / "reviews",
                state_root=Path(temp.name) / "state",
                environment_allowlist=frozenset(),
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(ReviewError, "modified the candidate worktree"):
                run_reviewer(root, t, result, policy, reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
        finally:
            temp.cleanup()

    def test_reviewer_cannot_move_protected_ref(self):
        temp, root, t, result = make_candidate_repo()
        try:
            git(root, "update-ref", "refs/heads/main", t["base_sha"])
            code = (
                "import subprocess; "
                "subprocess.run(['git','update-ref','refs/heads/main','HEAD'],check=True)"
            )
            policy = ReviewerPolicy(
                reviewer_commands={"independent-review": (sys.executable, "-c", code)},
                review_root=Path(temp.name) / "reviews",
                state_root=Path(temp.name) / "state",
                environment_allowlist=frozenset(),
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(ReviewError, "protected ref changed during reviewer"):
                run_reviewer(
                    root,
                    t,
                    result,
                    policy,
                    reviewer_profile="independent-review",
                    reviewer_identity="reviewer/terra",
                )
        finally:
            temp.cleanup()

    def test_reviewer_command_produces_canonical_independent_review(self):
        temp, root, t, result = make_candidate_repo()
        try:
            payload = json.dumps(decision())
            code = (
                "import pathlib,sys; "
                f"pathlib.Path(sys.argv[1]).write_text({payload!r})"
            )
            policy = ReviewerPolicy(
                reviewer_commands={"independent-review": (sys.executable, "-c", code, "{review_output}")},
                review_root=Path(temp.name) / "reviews",
                state_root=Path(temp.name) / "state",
                environment_allowlist=frozenset(),
                command_timeout_seconds=30,
            )
            review = run_reviewer(root, t, result, policy, reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
            self.assertEqual(review["verdict"], "pass")
            self.assertTrue(review["independent"])
            self.assertEqual(review["candidate_sha"], result["candidate_sha"])
            self.assertEqual(coordinator_action(review), "complete_task")
        finally:
            temp.cleanup()

    def test_publish_review_is_immutable_and_comment_is_non_authoritative(self):
        temp, root, t, result = make_candidate_repo()
        try:
            review = build_review(root, t, result, decision(), reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
            transport = FakeTransport()
            plane = GitHubControlPlane(t["repository"], transport)
            published = publish_review(plane, t, review, branch_ref=t["origin"]["ref"], pr_number=82)
            self.assertEqual(published["commit_sha"], "a" * 40)
            self.assertEqual(published["comment_id"], 1234)
            self.assertIn(f"workflow/local-execution/reviews/{t['task_id']}.json", transport.files)
            with self.assertRaisesRegex(ReviewError, "overwrite"):
                publish_review(plane, t, review, branch_ref=t["origin"]["ref"])
        finally:
            temp.cleanup()

    def test_reviewer_environment_does_not_inherit_github_token_by_default(self):
        policy = ReviewerPolicy(
            reviewer_commands={"independent-review": ("reviewer",)},
            review_root=Path("/tmp/reviews"),
            state_root=Path("/tmp/state"),
            environment_allowlist=frozenset(),
            command_timeout_seconds=30,
        )
        old = os.environ.get("GITHUB_TOKEN")
        os.environ["GITHUB_TOKEN"] = "secret-token"
        try:
            env = reviewer_environment(policy)
            self.assertNotIn("GITHUB_TOKEN", env)
        finally:
            if old is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = old

    def test_publish_review_rejects_repository_or_control_ref_mismatch(self):
        temp, root, t, result = make_candidate_repo()
        try:
            review = build_review(root, t, result, decision(), reviewer_profile="independent-review", reviewer_identity="reviewer/terra")
            with self.assertRaisesRegex(ReviewError, "repository mismatch"):
                publish_review(GitHubControlPlane("element-bendr/other", FakeTransport()), t, review, branch_ref=t["origin"]["ref"])
            with self.assertRaisesRegex(ReviewError, "origin control ref"):
                publish_review(GitHubControlPlane(t["repository"], FakeTransport()), t, review, branch_ref="refs/heads/other")
        finally:
            temp.cleanup()

    def test_coordinator_action_maps_verdict_without_reinterpretation(self):
        self.assertEqual(coordinator_action({"verdict": "pass"}), "complete_task")
        self.assertEqual(coordinator_action({"verdict": "fix_required"}), "create_fix_task")
        self.assertEqual(coordinator_action({"verdict": "stop"}), "escalate")


if __name__ == "__main__":
    unittest.main()
