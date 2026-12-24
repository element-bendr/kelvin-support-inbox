#!/usr/bin/env python3
"""Finalize the canonical template release using the maintainer's own gh credentials.

Read-only by default. --apply requires GitHub repository Administration:write,
and GitHub CLI authentication on the local maintainer machine.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = "element-bendr/icm-repo-template"
RULESET = "ICM protected main"
CHECK_NAME = "self-test"
ROOT = Path(__file__).resolve().parents[1]


class FinalizationError(RuntimeError):
    pass


def command(*argv: str, input_text: str | None = None) -> str:
    try:
        p = subprocess.run(argv, input=input_text, text=True, capture_output=True, check=False, timeout=45)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FinalizationError(f"unable to execute {argv[0]}: {exc}") from exc
    if p.returncode != 0:
        raise FinalizationError(f"{argv[0]} {argv[1] if len(argv) > 1 else ''} failed: {(p.stderr or p.stdout).strip()}")
    return p.stdout.strip()


def api(path: str, *, body: dict[str, Any] | None = None) -> Any:
    argv = ["gh", "api", "-H", "Accept: application/vnd.github+json"]
    if body is not None:
        argv.extend(["--method", "POST", "--input", "-"])
    argv.append(path)
    output = command(*argv, input_text=json.dumps(body) if body is not None else None)
    try:
        return json.loads(output)
    except json.JSONDecodeError as exc:
        raise FinalizationError(f"non-JSON GitHub API response for {path}") from exc


def optional_api(path: str) -> Any | None:
    try:
        return api(path)
    except FinalizationError as exc:
        message = str(exc).lower()
        if "(http 404)" in message or "not found (http 404)" in message:
            return None
        raise


def ruleset_payload() -> dict[str, Any]:
    return {
        "name": RULESET,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "required_linear_history"},
            {
                "type": "pull_request",
                "parameters": {
                    "dismiss_stale_reviews_on_push": False,
                    "require_code_owner_review": False,
                    "required_approving_review_count": 0,
                    "required_review_thread_resolution": True,
                    "require_last_push_approval": False,
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [{"context": CHECK_NAME}],
                },
            },
        ],
    }


def verify_ruleset(existing: dict[str, Any]) -> None:
    desired = ruleset_payload()
    for key in ("target", "enforcement"):
        if existing.get(key) != desired[key]:
            raise FinalizationError(f"existing {RULESET} has unexpected {key}: {existing.get(key)!r}")
    included = existing.get("conditions", {}).get("ref_name", {}).get("include", [])
    if "refs/heads/main" not in included:
        raise FinalizationError(f"{RULESET} does not target main")
    rules = {rule.get("type"): rule.get("parameters", {}) for rule in existing.get("rules", [])}
    for required in ("deletion", "non_fast_forward", "required_linear_history", "pull_request", "required_status_checks"):
        if required not in rules:
            raise FinalizationError(f"{RULESET} missing required rule: {required}")
    checks = rules["required_status_checks"]
    if checks.get("strict_required_status_checks_policy") is not True:
        raise FinalizationError("required status checks are not strict")
    if CHECK_NAME not in [item.get("context") for item in checks.get("required_status_checks", [])]:
        raise FinalizationError(f"required status check {CHECK_NAME!r} missing")
    pull = rules["pull_request"]
    if pull.get("required_approving_review_count") != 0:
        raise FinalizationError("unexpected reviewer requirement for single-maintainer repository")
    if pull.get("required_review_thread_resolution") is not True:
        raise FinalizationError("review-thread resolution is not required")
    if existing.get("bypass_actors"):
        raise FinalizationError("unexpected bypass actors on main protection ruleset")


def successful_main_ci(runs: list[dict[str, Any]], sha: str) -> bool:
    return any(
        r.get("head_sha") == sha
        and r.get("head_branch") == "main"
        and r.get("event") == "push"
        and r.get("name") == "Canonical ICM Template Self-Test"
        and r.get("status") == "completed"
        and r.get("conclusion") == "success"
        for r in runs
    )


def verify_local_sha(remote_sha: str) -> None:
    branch = command("git", "-C", str(ROOT), "branch", "--show-current")
    local_sha = command("git", "-C", str(ROOT), "rev-parse", "HEAD")
    if branch != "main" or local_sha != remote_sha:
        raise FinalizationError(
            f"run from an updated local main branch at {remote_sha}, not {branch}@{local_sha}"
        )
    if command("git", "-C", str(ROOT), "status", "--porcelain"):
        raise FinalizationError("local checkout is dirty; use a clean checkout before release")


def ensure_protection(*, apply: bool) -> bool:
    listed = api(f"repos/{REPO}/rulesets?per_page=100")
    if not isinstance(listed, list):
        raise FinalizationError("unexpected repository rulesets API response")
    matches = [item for item in listed if item.get("name") == RULESET]
    if len(matches) > 1:
        raise FinalizationError("ambiguous duplicate main rulesets")
    if not matches:
        if not apply:
            print("PENDING: main ruleset absent. --apply would create it.")
            return False
        print("Creating mandatory main ruleset with the maintainer's GitHub permissions...")
        created = api(f"repos/{REPO}/rulesets", body=ruleset_payload())
        ruleset_id = created.get("id")
        if not isinstance(ruleset_id, int):
            raise FinalizationError("GitHub did not confirm ruleset creation")
    else:
        ruleset_id = matches[0].get("id")
    detail = api(f"repos/{REPO}/rulesets/{ruleset_id}")
    verify_ruleset(detail)
    if api(f"repos/{REPO}/branches/main").get("protected") is not True:
        raise FinalizationError("GitHub does not report main as protected after ruleset verification")
    print(f"PASS: main ruleset #{ruleset_id} active; pull requests, {CHECK_NAME}, linear history, no deletion/force-push.")
    return True


def check_release(tag: str, sha: str) -> bool:
    tag_ref = optional_api(f"repos/{REPO}/git/ref/tags/{tag}")
    if tag_ref is not None:
        target = tag_ref.get("object", {})
        if target.get("type") != "commit" or target.get("sha") != sha:
            raise FinalizationError(f"{tag} exists but does not point to the verified main SHA")
    release = optional_api(f"repos/{REPO}/releases/tags/{tag}")
    if release is not None:
        if tag_ref is None or release.get("draft") or release.get("prerelease"):
            raise FinalizationError("existing release has incomplete or unexpected provenance")
        print(f"PASS: existing SHA-verified release: {release.get('html_url')}")
        return True
    return False


def finalize(*, apply: bool) -> bool:
    metadata = api(f"repos/{REPO}")
    if metadata.get("full_name") != REPO or metadata.get("default_branch") != "main":
        raise FinalizationError("repository or default branch changed; refusing administration")
    if metadata.get("is_template") is not True:
        raise FinalizationError("repository is no longer marked as GitHub template")
    branch = api(f"repos/{REPO}/branches/main")
    sha = branch.get("commit", {}).get("sha")
    if not isinstance(sha, str) or len(sha) != 40:
        raise FinalizationError("cannot resolve exact remote main commit")
    verify_local_sha(sha)
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not version or not all(part.isdigit() for part in version.split(".")) or len(version.split(".")) != 3:
        raise FinalizationError("VERSION must be a stable three-component numeric semantic version")
    notes = ROOT / "docs" / "releases" / f"{version}.md"
    if not notes.is_file() or not notes.read_text(encoding="utf-8").strip():
        raise FinalizationError("missing authored release notes")
    tag = f"icm-v{version}"
    runs = api(f"repos/{REPO}/actions/runs?branch=main&per_page=30")
    if not successful_main_ci(runs.get("workflow_runs", []), sha):
        raise FinalizationError(f"no successful canonical push self-test for main SHA {sha}")
    print(f"PASS: template source and main CI verified at {sha} ({tag}).")
    if not ensure_protection(apply=apply):
        return False
    if check_release(tag, sha):
        return True
    if not apply:
        print(f"PENDING: --apply would publish {tag} at {sha}.")
        return False
    # Verify the protected branch still points to the certified source after administrative writes.
    if api(f"repos/{REPO}/branches/main").get("commit", {}).get("sha") != sha:
        raise FinalizationError("main moved during finalization; refusing to tag a stale commit")
    args = ["gh", "release", "create", tag, "--repo", REPO, "--target", sha,
            "--title", f"ICM Repo Template {version}", "--notes-file", str(notes), "--latest"]
    if optional_api(f"repos/{REPO}/git/ref/tags/{tag}") is not None:
        args.append("--verify-tag")
    print(command(*args))
    if not check_release(tag, sha):
        raise FinalizationError("release publishing returned success but independent verification failed")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Protect main and publish the exact-SHA ICM template release.")
    parser.add_argument("--apply", action="store_true", help="create ruleset and release (default: read-only verification)")
    args = parser.parse_args()
    try:
        complete = finalize(apply=args.apply)
    except FinalizationError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 2
    if complete:
        print("FINALIZATION: PASS")
        return 0
    print("FINALIZATION: PENDING (no release claimed)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
