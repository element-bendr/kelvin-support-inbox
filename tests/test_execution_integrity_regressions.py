from __future__ import annotations

import sys
import unittest
from pathlib import Path

from test_local_runner import git, make_repo, task

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/icm"))

from local_runner import RunnerError, RunnerPolicy, execute_task


EXECUTOR = (
    "from pathlib import Path; import subprocess; "
    "Path('src/result.txt').write_text('done\\n'); "
    "subprocess.run(['git','add','src/result.txt'],check=True); "
    "subprocess.run(['git','commit','-qm','bounded result'],check=True)"
)


class ValidatorIntegrityTests(unittest.TestCase):
    def run_scenario(self, task_id: str, validation_code: str, *, allow_pass: bool = False):
        temp, root, base = make_repo()
        try:
            policy = RunnerPolicy(
                repository="element-bendr/example",
                trusted_control_refs=frozenset({"refs/heads/control"}),
                executor_commands={"bounded-implementation": (sys.executable, "-c", EXECUTOR)},
                validation_commands={"unit": (sys.executable, "-c", validation_code)},
                worktree_root=Path(temp.name) / "worktrees",
                state_root=Path(temp.name) / "state",
                command_timeout_seconds=30,
            )
            candidate = task(base, task_id)
            if allow_pass:
                outcome = execute_task(root, candidate, policy, trusted_ref_sha=base)
                self.assertEqual(outcome["changed_paths"], ["src/result.txt"])
                self.assertEqual(outcome["candidate_sha"], git(policy.worktree_root / task_id, "rev-parse", "HEAD"))
            else:
                with self.assertRaisesRegex(RunnerError, "validator"):
                    execute_task(root, candidate, policy, trusted_ref_sha=base)
                self.assertFalse((policy.state_root / "outcomes" / f"{task_id}.json").exists())
            self.assertEqual(git(root, "rev-parse", "main"), base)
        finally:
            temp.cleanup()

    def test_read_only_validator_preserves_candidate(self):
        self.run_scenario(
            "read-only-validator",
            "from pathlib import Path; assert Path('src/result.txt').read_text() == 'done\\n'",
            allow_pass=True,
        )

    def test_validator_cannot_commit_unauthorized_file(self):
        self.run_scenario(
            "validator-out-of-scope",
            "from pathlib import Path; import subprocess; "
            "Path('other.txt').write_text('unauthorized'); "
            "subprocess.run(['git','add','other.txt'],check=True); "
            "subprocess.run(['git','commit','-qm','unauthorized validation commit'],check=True)",
        )

    def test_validator_cannot_leave_dirty_tree(self):
        self.run_scenario(
            "validator-dirty",
            "from pathlib import Path; Path('src/result.txt').write_text('changed')",
        )

    def test_validator_cannot_rewrite_existing_commit(self):
        self.run_scenario(
            "validator-rewrite",
            "import subprocess, os; "
            "os.environ['GIT_COMMITTER_DATE']='2001-01-01T00:00:00+00:00'; "
            "subprocess.run(['git','commit','--amend','--no-edit','--allow-empty'],check=True)",
        )
