from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/icm"))

from candidate_publish import CandidatePublishError, publish_candidate


def git(root: Path, *args: str, check: bool = True) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return completed.stdout.strip()


class LocalPlane:
    def __init__(self, bare: Path):
        self.bare = bare

    def read_ref(self, ref: str) -> str | None:
        completed = subprocess.run(
            ["git", "--git-dir", str(self.bare), "rev-parse", "--verify", ref],
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip() if completed.returncode == 0 else None


def setup_repo(tmp: Path) -> tuple[Path, Path, str, str]:
    root = tmp / "repo"
    bare = tmp / "remote.git"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.com")
    git(root, "remote", "add", "origin", "https://github.com/element-bendr/example.git")
    git(root, "remote", "set-url", "--push", "origin", str(bare))
    (root / "a.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", "a.txt")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "a.txt").write_text("candidate\n", encoding="utf-8")
    git(root, "add", "a.txt")
    git(root, "commit", "-qm", "candidate")
    candidate = git(root, "rev-parse", "HEAD")
    return root, bare, base, candidate


class CandidatePublishTests(unittest.TestCase):
    def test_create_only_candidate_publication_is_idempotent_for_same_sha(self):
        with tempfile.TemporaryDirectory() as td:
            root, bare, base, candidate = setup_repo(Path(td))
            plane = LocalPlane(bare)
            ref = publish_candidate(
                root,
                plane,
                repository="element-bendr/example",
                task_id="candidate-001",
                base_sha=base,
                candidate_sha=candidate,
            )
            self.assertEqual(ref, "refs/heads/icm/candidates/candidate-001")
            self.assertEqual(plane.read_ref(ref), candidate)
            self.assertEqual(
                publish_candidate(
                    root,
                    plane,
                    repository="element-bendr/example",
                    task_id="candidate-001",
                    base_sha=base,
                    candidate_sha=candidate,
                ),
                ref,
            )

    def test_existing_different_candidate_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root, bare, base, candidate = setup_repo(Path(td))
            plane = LocalPlane(bare)
            ref = publish_candidate(
                root,
                plane,
                repository="element-bendr/example",
                task_id="candidate-002",
                base_sha=base,
                candidate_sha=candidate,
            )
            (root / "b.txt").write_text("other\n", encoding="utf-8")
            git(root, "add", "b.txt")
            git(root, "commit", "-qm", "other")
            other = git(root, "rev-parse", "HEAD")
            with self.assertRaisesRegex(CandidatePublishError, "different SHA"):
                publish_candidate(
                    root,
                    plane,
                    repository="element-bendr/example",
                    task_id="candidate-002",
                    base_sha=base,
                    candidate_sha=other,
                )
            self.assertEqual(plane.read_ref(ref), candidate)

    def test_remote_repository_mismatch_fails_before_push(self):
        with tempfile.TemporaryDirectory() as td:
            root, bare, base, candidate = setup_repo(Path(td))
            git(root, "remote", "set-url", "origin", "https://github.com/element-bendr/wrong.git")
            plane = LocalPlane(bare)
            with self.assertRaisesRegex(CandidatePublishError, "repository mismatch"):
                publish_candidate(
                    root,
                    plane,
                    repository="element-bendr/example",
                    task_id="candidate-003",
                    base_sha=base,
                    candidate_sha=candidate,
                )
            self.assertIsNone(plane.read_ref("refs/heads/icm/candidates/candidate-003"))


if __name__ == "__main__":
    unittest.main()
