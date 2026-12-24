#!/usr/bin/env python3
"""Plan or apply ICM adoption into an existing Git repository.

Copies the ICM runtime (scripts, schemas, graph schema contract, templates)
from this checkout into a target repository and seeds the workflow skeleton.
Dry-run by default. A differing runtime file blocks adoption unless --upgrade
is given and the target has no uncommitted changes on that path, so every
upgrade is a reviewable Git diff. Seed files (repository-owned state such as
workflow/index.json) are only ever created. A foreign `.icm/graph` store is
never reinterpreted.
"""
from __future__ import annotations

import argparse
import filecmp
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

from icm_graph_store import GraphStoreError, load_graph
from icm_io import safe_repo_path

SOURCE_ROOT = Path(__file__).resolve().parents[1]
TREES = ("scripts", "schemas", ".icm/schema", "templates/icm")
RUNTIME_EXTRA_FILES = ("docs/icm-conventions.md",)
SEED_FILES = ("workflow/index.json", "workflow/README.md", "CLAUDE.md")
# ICM scaffold seeded only when its directory is missing, so a repository's
# own stages or shared material is never mixed with the sample.
SEED_WHEN_DIR_MISSING = {
    "stages": ("stages/01-intake/CONTEXT.md", "stages/01-intake/references/.gitkeep", "stages/01-intake/output/.gitkeep"),
    "shared": ("shared/.gitkeep",),
    "skills": ("skills/.gitkeep",),
}
ALL_SEED_FILES = (*SEED_FILES, *(path for paths in SEED_WHEN_DIR_MISSING.values() for path in paths))
GRAPH_STORE_FILES = ("nodes.jsonl", "edges.jsonl", "schema-version.json")
IGNORED_PARTS = {"__pycache__"}


class AdoptError(RuntimeError):
    pass


def _git_toplevel(path: Path) -> Path | None:
    proc = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=False,
    )
    return Path(proc.stdout.strip()).resolve() if proc.returncode == 0 else None


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(repo), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AdoptError(f"git {args[0]} failed in {repo}: {proc.stderr.strip()}")
    return proc.stdout


def _source_state(source: Path) -> tuple[str | None, list[str]]:
    """Commit of the source checkout and its runtime paths with uncommitted changes."""
    if _git_toplevel(source) is None:
        return None, []
    commit = _git(source, "rev-parse", "HEAD").strip()
    dirty = sorted(
        path for path, states in _path_states(source, [*TREES, *RUNTIME_EXTRA_FILES, *ALL_SEED_FILES]).items()
        if not (states == {"ignored"} and IGNORED_PARTS.intersection(Path(path).parts))
    )
    return commit, dirty


def _path_states(repo: Path, paths: list[str]) -> dict[str, set[str]]:
    """Git working-tree/index state per path: modified, deleted, renamed, untracked, ignored."""
    states: dict[str, set[str]] = {}
    if not paths:
        return states
    fields = _git(
        repo, "status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all", "--", *paths,
    ).split("\0")
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if code == "!!":
            states.setdefault(path, set()).add("ignored")
        elif code == "??":
            states.setdefault(path, set()).add("untracked")
        else:
            if "D" in code:
                states.setdefault(path, set()).add("deleted")
            if code[0] in "RC":
                states.setdefault(path, set()).add("renamed")
                states.setdefault(fields[index], set()).add("renamed")
                index += 1
            states.setdefault(path, set()).add("modified")
    return states


def _tracked_flags(repo: Path, paths: list[str]) -> dict[str, str]:
    """Tracked paths mapped to their `git ls-files -v` tag (H normal, S skip-worktree, lowercase assume-unchanged)."""
    if not paths:
        return {}
    result: dict[str, str] = {}
    for entry in _git(repo, "ls-files", "-v", "-z", "--", *paths).split("\0"):
        if len(entry) > 2:
            result[entry[2:]] = entry[0]
    return result


def _symlinked(root: Path, relative: str) -> bool:
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def runtime_files(source: Path = SOURCE_ROOT) -> list[str]:
    files: set[str] = set()
    for tree in TREES:
        base = source / tree
        if not base.is_dir():
            raise AdoptError(f"source checkout is missing ICM runtime tree: {tree}")
        for path in base.rglob("*"):
            relative = path.relative_to(source)
            if path.is_file() and not IGNORED_PARTS.intersection(relative.parts) and path.suffix != ".pyc":
                files.add(relative.as_posix())
    for relative in RUNTIME_EXTRA_FILES:
        if not (source / relative).is_file():
            raise AdoptError(f"source checkout is missing ICM runtime file: {relative}")
        files.add(relative)
    return sorted(files)


def foreign_graph_store(target: Path) -> list[str]:
    """Return graph-store files present when the store is not a complete ICM store."""
    base = target / ".icm" / "graph"
    if not base.is_dir():
        return []
    entries = sorted(p.name for p in base.iterdir())
    present = [name for name in GRAPH_STORE_FILES if (base / name).exists()]
    extra = [name for name in entries if name not in GRAPH_STORE_FILES]
    if not entries:
        return []
    if len(present) == len(GRAPH_STORE_FILES) and not extra:
        try:
            load_graph(target)
        except GraphStoreError:
            return entries
        return []
    return entries


def plan_adoption(target: Path, source: Path = SOURCE_ROOT, *, upgrade: bool = False) -> dict[str, Any]:
    target = Path(target).resolve()
    if not target.is_dir():
        raise AdoptError(f"target is not a directory: {target}")
    top = _git_toplevel(target)
    if top is None:
        raise AdoptError(f"target is not a Git repository: {target}; ICM is Git-backed, run `git init` first")
    if top != target:
        raise AdoptError(f"target must be the repository root ({top}), not a subdirectory")
    if target == source.resolve():
        raise AdoptError("target is the ICM source checkout itself")

    runtime = runtime_files(source)
    seeds = [*SEED_FILES, *(
        path for directory, paths in SEED_WHEN_DIR_MISSING.items()
        if not safe_repo_path(target, directory).exists() for path in paths
    )]
    blockers: list[str] = []
    symlinked = [path for path in [*runtime, *seeds] if _symlinked(target, path)]
    if symlinked:
        raise AdoptError(
            f"target has symlinks on ICM runtime path(s) ({', '.join(symlinked[:5])}); "
            "replace them with regular files/directories before adopting"
        )

    create: list[str] = []
    same: list[str] = []
    conflicts: list[str] = []
    for relative in runtime:
        destination = safe_repo_path(target, relative)
        if not destination.exists():
            create.append(relative)
        elif destination.is_file() and filecmp.cmp(source / relative, destination, shallow=False):
            same.append(relative)
        else:
            conflicts.append(relative)
    for relative in seeds:
        if not (source / relative).is_file():
            raise AdoptError(f"source checkout is missing ICM seed file: {relative}")
        (same if safe_repo_path(target, relative).exists() else create).append(relative)

    states = _path_states(target, create + conflicts)
    pending = sorted(path for path in create if states.get(path, set()) & {"deleted", "renamed"})
    if pending:
        blockers.append(
            f"uncommitted deletion/rename of {len(pending)} runtime path(s) ({', '.join(pending[:5])}); "
            "commit or restore them first, adoption will not undo them"
        )

    update: list[str] = []
    if conflicts and upgrade:
        flags = _tracked_flags(target, conflicts)
        unsafe = sorted(
            path for path in conflicts
            if not safe_repo_path(target, path).is_file() or flags.get(path) != "H" or states.get(path)
        )
        if unsafe:
            blockers.append(
                f"{len(unsafe)} runtime path(s) are not tracked, clean, regular files "
                f"({', '.join(unsafe[:5])}); commit them (and clear skip-worktree/assume-unchanged) "
                "so the upgrade is a reviewable, revertible diff"
            )
        else:
            update, conflicts = conflicts, []
    if conflicts:
        blockers.append(
            f"{len(conflicts)} existing file(s) differ from the ICM runtime; "
            "rerun with --upgrade on a branch to replace them as a reviewable Git diff"
        )
    foreign = foreign_graph_store(target)
    if foreign:
        blockers.append(
            ".icm/graph holds a non-ICM or incomplete graph store "
            f"({', '.join(foreign)}); move it aside (e.g. `git mv .icm/graph .icm/legacy-graph`) "
            "and migrate its records deliberately; ICM will not reinterpret it"
        )

    source_commit, source_dirty = _source_state(source)
    version_file = source / "VERSION"
    return {
        "status": "BLOCKED" if blockers else "READY",
        "target": str(target),
        "source_version": version_file.read_text(encoding="utf-8").strip() if version_file.exists() else None,
        "source_commit": source_commit,
        "source_dirty": source_dirty,
        "create": create,
        "update": update,
        "unchanged": same,
        "conflicts": conflicts,
        "blockers": blockers,
        "next": [
            "python3 scripts/icm.py audit",
            "python3 scripts/icm_sync.py",
            "python3 scripts/icm.py validate",
            "record source_version/source_commit as the adopted template version in HANDOFF.md",
        ],
    }


def adopt(target: Path, *, write: bool = False, upgrade: bool = False, source: Path = SOURCE_ROOT) -> dict[str, Any]:
    plan = plan_adoption(target, source, upgrade=upgrade)
    written: list[str] = []
    if write and plan["status"] == "READY":
        root = Path(plan["target"])
        for relative in plan["create"] + plan["update"]:
            destination = safe_repo_path(root, relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, destination)
            written.append(relative)
    return {**plan, "written": written}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan or apply ICM adoption into an existing Git repository")
    parser.add_argument("target", help="root of the Git repository to adopt ICM into")
    parser.add_argument("--write", action="store_true", help="copy the planned files (default: dry run)")
    parser.add_argument("--upgrade", action="store_true",
                        help="replace differing runtime files whose paths have no uncommitted changes")
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    args = parser.parse_args(argv)
    try:
        result = adopt(Path(args.target), write=args.write, upgrade=args.upgrade)
    except AdoptError as exc:
        if args.json:
            print(json.dumps({"status": "ERROR", "error": str(exc)}, indent=2))
        else:
            print(f"ICM ADOPT: ERROR: {exc}")
        return 2

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        mode = "WRITE" if args.write else "DRY-RUN"
        print(f"ICM ADOPT: {result['status']} ({mode}) target={result['target']}")
        dirty = " (DIRTY: uncommitted source changes are being copied)" if result["source_dirty"] else ""
        print(f"source: {result['source_version']} @ {result['source_commit']}{dirty}")
        print(f"create={len(result['create'])} update={len(result['update'])} unchanged={len(result['unchanged'])} "
              f"conflicts={len(result['conflicts'])} written={len(result['written'])}")
        for path in result["conflicts"]:
            print(f"  conflict: {path}")
        for blocker in result["blockers"]:
            print(f"BLOCKER: {blocker}")
        if result["status"] == "READY":
            print("next: " + " && ".join(result["next"][:4]))
    return 0 if result["status"] == "READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
