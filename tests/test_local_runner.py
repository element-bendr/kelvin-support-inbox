from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts/icm"))

from local_runner import (
    ClaimConflict,
    GitRefClaimStore,
    LocalLockConflict,
    LocalTaskLock,
    RunnerError,
    RunnerPolicy,
    execute_task,
    prepare_worktree,
)
from task_validate import validate_changed_paths, validate_task


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def make_repo() -> tuple[tempfile.TemporaryDirectory, Path, str]:
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name) / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "branch", "-M", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "schemas").mkdir()
    (root / "schemas/icm-task.schema.json").write_text(
        (REPO_ROOT / "schemas/icm-task.schema.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (root / "src").mkdir()
    (root / "src/base.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    git(root, "branch", "control")
    return temp, root, base


def task(base: str, task_id: str = "runner-core-test") -> dict:
    return {
        "schema_version": 1,
        "record_type": "task",
        "task_id": task_id,
        "repository": "element-bendr/example",
        "workflow_id": "local-execution-bridge",
        "stage_id": "03-local-runner",
        "base_sha": base,
        "trusted_ref": "refs/heads/control",
        "origin": {
            "kind": "same_repository_control",
            "ref": "refs/heads/control",
            "actor": "coordinator",
            "commit_sha": base,
        },
        "executor_profile": "bounded-implementation",
        "review_policy": "independent",
        "scope": ["Modify one bounded file."],
        "write_paths": ["src/**"],
        "protected_paths": ["protected/**"],
        "protected_refs": ["refs/heads/main"],
        "acceptance": ["Candidate is committed and validation passes."],
        "validation": ["unit"],
        "stop_conditions": ["Any write leaves src/**."],
        "claim": {
            "strategy": "atomic_git_ref",
            "ref_prefix": "refs/heads/icm/claims/",
            "allow_force_update": False,
            "stale_takeover": "coordinator_authorized_only",
        },
    }


class LocalRunnerTests(unittest.TestCase):
    def test_task_validation_rejects_stale_base(self):
        temp, root, base = make_repo()
        try:
            errors = validate_task(
                root,
                task(base),
                expected_repository="element-bendr/example",
                trusted_control_refs={"refs/heads/control"},
                allowed_validation_ids={"unit"},
                trusted_ref_sha="9" * 40,
            )
            self.assertTrue(any("stale base SHA" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_task_validation_rejects_untrusted_control_ref(self):
        temp, root, base = make_repo()
        try:
            candidate = task(base)
            candidate["origin"]["ref"] = "refs/heads/untrusted"
            errors = validate_task(
                root,
                candidate,
                expected_repository="element-bendr/example",
                trusted_control_refs={"refs/heads/control"},
                allowed_validation_ids={"unit"},
                trusted_ref_sha=base,
            )
            self.assertTrue(any("untrusted control ref" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_invalid_schema_fails_closed(self):
        temp, root, base = make_repo()
        try:
            candidate = task(base)
            candidate["unexpected"] = True
            errors = validate_task(
                root,
                candidate,
                expected_repository="element-bendr/example",
                trusted_control_refs={"refs/heads/control"},
                allowed_validation_ids={"unit"},
                trusted_ref_sha=base,
            )
            self.assertTrue(any("unsupported field" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_non_allowlisted_validation_id_fails_closed(self):
        temp, root, base = make_repo()
        try:
            candidate = task(base)
            candidate["validation"] = ["arbitrary-command"]
            errors = validate_task(
                root,
                candidate,
                expected_repository="element-bendr/example",
                trusted_control_refs={"refs/heads/control"},
                allowed_validation_ids={"unit"},
                trusted_ref_sha=base,
            )
            self.assertTrue(any("not allowlisted" in error for error in errors), errors)
        finally:
            temp.cleanup()

    def test_changed_paths_enforce_write_scope_and_protected_state(self):
        candidate = task("1" * 40)
        self.assertEqual(validate_changed_paths(candidate, ["src/ok.txt"]), [])
        errors = validate_changed_paths(candidate, ["other/no.txt", "protected/secret.txt"])
        self.assertTrue(any("outside declared write scope" in error for error in errors))
        self.assertTrue(any("protected state" in error for error in errors))

    def test_claim_is_create_only(self):
        temp, root, base = make_repo()
        try:
            store = GitRefClaimStore(root)
            ref = store.create("runner-core-test", base)
            self.assertEqual(ref, "refs/heads/icm/claims/runner-core-test")
            self.assertEqual(store.read("runner-core-test"), base)
            with self.assertRaises(ClaimConflict):
                store.create("runner-core-test", base)
        finally:
            temp.cleanup()

    def test_local_lock_is_create_only(self):
        with tempfile.TemporaryDirectory() as td:
            lock = Path(td) / "task.lock"
            with LocalTaskLock(lock, "first"):
                with self.assertRaises(LocalLockConflict):
                    with LocalTaskLock(lock, "second"):
                        pass
            self.assertFalse(lock.exists())

    def test_prepare_worktree_uses_exact_base_without_touching_main(self):
        temp, root, base = make_repo()
        try:
            worktrees = Path(temp.name) / "worktrees"
            wt = prepare_worktree(root, worktrees, "runner-core-test", base)
            self.assertEqual(git(wt, "rev-parse", "HEAD"), base)
            self.assertEqual(git(root, "rev-parse", "main"), base)
            self.assertEqual(git(wt, "branch", "--show-current"), "icm/run/runner-core-test")
        finally:
            temp.cleanup()

    def test_existing_dirty_worktree_is_not_reused(self):
        temp, root, base = make_repo()
        try:
            worktrees = Path(temp.name) / "worktrees"
            wt = prepare_worktree(root, worktrees, "runner-core-test", base)
            (wt / "dirty.txt").write_text("dirty", encoding="utf-8")
            with self.assertRaises(RunnerError):
                prepare_worktree(root, worktrees, "runner-core-test", base)
        finally:
            temp.cleanup()

    def test_end_to_end_runner_claims_commits_scoped_change_and_validates(self):
        temp, root, base = make_repo()
        try:
            worktrees = Path(temp.name) / "worktrees"
            state = Path(temp.name) / "state"
            executor_code = (
                "from pathlib import Path; import subprocess; "
                "Path('src/result.txt').write_text('done\\n'); "
                "subprocess.run(['git','add','src/result.txt'],check=True); "
                "subprocess.run(['git','commit','-qm','bounded result'],check=True)"
            )
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={"bounded-implementation": (sys.executable, "-c", executor_code)},
                validation_commands={"unit": (sys.executable, "-c", "from pathlib import Path; import json, os; assert Path('src/result.txt').read_text() == 'done\\n'")},
                worktree_root=worktrees,
                state_root=state,
                command_timeout_seconds=30,
            )
            outcome = execute_task(root, task(base), policy, trusted_ref_sha=base)
            self.assertNotEqual(outcome["candidate_sha"], base)
            self.assertEqual(outcome["changed_paths"], ["src/result.txt"])
            self.assertEqual(outcome["protected_state"], "unchanged")
            self.assertEqual(outcome["validation"][0]["status"], "pass")
            self.assertNotIn("stdout", outcome["validation"][0])
            self.assertNotIn("stderr", outcome["validation"][0])
            task_context = state / "tasks" / "runner-core-test.json"
            self.assertTrue(task_context.is_file())
            context = json.loads(task_context.read_text(encoding="utf-8"))
            self.assertEqual(context["task"]["task_id"], "runner-core-test")
            self.assertEqual(git(root, "rev-parse", "main"), base)
            self.assertEqual(GitRefClaimStore(root).read("runner-core-test"), base)
        finally:
            temp.cleanup()

    def test_executor_cannot_move_protected_ref(self):
        temp, root, base = make_repo()
        try:
            code = (
                "from pathlib import Path; import subprocess; "
                "Path('src/result.txt').write_text('done\\n'); "
                "subprocess.run(['git','add','src/result.txt'],check=True); "
                "subprocess.run(['git','commit','-qm','bounded result'],check=True); "
                "subprocess.run(['git','update-ref','refs/heads/main','HEAD'],check=True)"
            )
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={"bounded-implementation": (sys.executable, "-c", code)},
                validation_commands={"unit": (sys.executable, "-c", "raise SystemExit(0)")},
                worktree_root=Path(temp.name) / "worktrees",
                state_root=Path(temp.name) / "state",
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(RunnerError, "protected ref changed during executor"):
                execute_task(root, task(base, "protected-ref-executor"), policy, trusted_ref_sha=base)
        finally:
            temp.cleanup()

    def test_executor_cannot_create_missing_protected_ref(self):
        temp, root, base = make_repo()
        try:
            candidate = task(base, "protected-ref-create")
            candidate["protected_refs"].append("refs/heads/release")
            code = (
                "from pathlib import Path; import subprocess; "
                "Path('src/result.txt').write_text('done\\n'); "
                "subprocess.run(['git','add','src/result.txt'],check=True); "
                "subprocess.run(['git','commit','-qm','bounded result'],check=True); "
                "subprocess.run(['git','update-ref','refs/heads/release','HEAD'],check=True)"
            )
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={"bounded-implementation": (sys.executable, "-c", code)},
                validation_commands={"unit": (sys.executable, "-c", "raise SystemExit(0)")},
                worktree_root=Path(temp.name) / "worktrees",
                state_root=Path(temp.name) / "state",
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(RunnerError, "refs/heads/release: missing ->"):
                execute_task(root, candidate, policy, trusted_ref_sha=base)
        finally:
            temp.cleanup()

    def test_validation_cannot_move_protected_ref(self):
        temp, root, base = make_repo()
        try:
            code = (
                "from pathlib import Path; import subprocess; "
                "Path('src/result.txt').write_text('done\\n'); "
                "subprocess.run(['git','add','src/result.txt'],check=True); "
                "subprocess.run(['git','commit','-qm','bounded result'],check=True)"
            )
            validation = (
                "import subprocess; "
                "subprocess.run(['git','update-ref','refs/heads/main','HEAD'],check=True)"
            )
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={"bounded-implementation": (sys.executable, "-c", code)},
                validation_commands={"unit": (sys.executable, "-c", validation)},
                worktree_root=Path(temp.name) / "worktrees",
                state_root=Path(temp.name) / "state",
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(RunnerError, "protected ref changed during validation unit"):
                execute_task(root, task(base, "protected-ref-validation"), policy, trusted_ref_sha=base)
        finally:
            temp.cleanup()

    def test_executor_cannot_leave_uncommitted_changes(self):
        temp, root, base = make_repo()
        try:
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={
                    "bounded-implementation": (
                        sys.executable,
                        "-c",
                        "from pathlib import Path; Path('src/result.txt').write_text('dirty')",
                    )
                },
                validation_commands={"unit": (sys.executable, "-c", "raise SystemExit(0)")},
                worktree_root=Path(temp.name) / "worktrees",
                state_root=Path(temp.name) / "state",
                command_timeout_seconds=30,
            )
            with self.assertRaisesRegex(RunnerError, "uncommitted changes"):
                execute_task(root, task(base, "dirty-runner-test"), policy, trusted_ref_sha=base)
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
