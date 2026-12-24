"""Keep the canonical ICM graph in step with its repository sources.

Initializes a missing graph, refreshes a stale one, and installs a
pre-commit hook that runs this script with ``--stage`` so commits carry a
fresh graph. Refresh keeps its own safety rules: a hand-edited graph is
never overwritten. The canonical template repository is never synced, so
its distributable payload stays graph-free.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from icm_init import InitConflict, initialize_repository
from icm_refresh import RefreshConflict, refresh_repository
from icm_validate import _canonical_graph_state

CANONICAL_REPOSITORY = "element-bendr/icm-repo-template"
HOOK_MARKER = "icm-graph-sync"
HOOK_SCRIPT = f"""#!/bin/sh
# {HOOK_MARKER}: keep .icm/ in step with its sources (scripts/icm_sync.py).
[ -f scripts/icm_sync.py ] || exit 0
exec python3 scripts/icm_sync.py --stage
"""
STAGED_PATHS = (".icm/graph", ".icm/state", ".icm/generated")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def is_canonical_template(root: Path) -> bool:
    url = _git(root, "config", "--get", "remote.origin.url").stdout.strip()
    return bool(re.search(rf"[/:]{re.escape(CANONICAL_REPOSITORY)}(\.git)?/?$", url))


def install_hook(root: Path) -> str:
    proc = _git(root, "rev-parse", "--git-path", "hooks")
    if proc.returncode != 0:
        return "skipped-no-git"
    hook = (root / proc.stdout.strip()) / "pre-commit"
    if hook.exists():
        return "present" if HOOK_MARKER in hook.read_text(encoding="utf-8", errors="replace") else "skipped-existing"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(HOOK_SCRIPT, encoding="utf-8")
    hook.chmod(0o755)
    return "installed"


def sync_graph(root: Path) -> dict[str, Any]:
    root = root.resolve()
    if is_canonical_template(root):
        return {"action": "skipped-canonical-template", "hook": "not-installed"}
    if _canonical_graph_state(root) == "absent":
        initialize_repository(root, write=True)
        action = "init"
    elif refresh_repository(root)["already_fresh"]:
        action = "fresh"
    else:
        refresh_repository(root, write=True)
        action = "refresh"
    return {"action": action, "hook": install_hook(root)}


def hook_notice(result: dict[str, Any]) -> str | None:
    if result["hook"] == "skipped-existing":
        return (
            "ICM: a pre-commit hook already exists; add `python3 scripts/icm_sync.py --stage` "
            "to it so commits keep .icm/ fresh"
        )
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".", help="repository root (default: current directory)")
    parser.add_argument("--stage", action="store_true", help="also stage .icm/ (pre-commit hook mode)")
    args = parser.parse_args(argv)
    root = Path(args.repo).resolve()
    try:
        result = sync_graph(root)
    except (InitConflict, RefreshConflict, ValueError, OSError) as exc:
        print(f"ICM SYNC: FAIL: {exc}", file=sys.stderr)
        print("Resolve the graph conflict, or bypass once with `git commit --no-verify`.", file=sys.stderr)
        return 1
    if args.stage and result["action"] != "skipped-canonical-template":
        existing = [path for path in STAGED_PATHS if (root / path).exists()]
        if existing and _git(root, "add", "--", *existing).returncode != 0:
            print("ICM SYNC: FAIL: could not stage .icm/", file=sys.stderr)
            return 1
    print(f"ICM SYNC: {result['action']} hook={result['hook']}")
    notice = hook_notice(result)
    if notice:
        print(notice, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
