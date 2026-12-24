"""Model the ICM folder structure as graph nodes.

Two sources, both authored by people:

- root ``CONTEXT.md``: project fields (purpose, class, risk tier, dependency
  role, CI policy) and the ``## Protected state`` bullets;
- ICM pipeline stages, following the upstream Interpretable Context
  Methodology layout (https://github.com/RinDig/Interpretable-Context-Methodology):
  ``stages/NN-name/CONTEXT.md`` contracts whose ``## Inputs`` and
  ``## Outputs`` tables name reference material (Layer 3) and working
  artifacts in ``output/`` folders (Layer 4).

Node and edge dictionaries are built by the caller's factories so the audit
keeps a single node format.
"""
from __future__ import annotations

import hashlib
import posixpath
import re
from pathlib import Path
from typing import Any, Callable

from icm_io import safe_repo_path

STAGES_ROOT = "stages"
STAGE_DIR_PATTERN = re.compile(r"^(\d{2})-([a-z0-9][a-z0-9-]*)$")
PLACEHOLDER_PATTERN = re.compile(r"<[^>\n]+>")
INLINE_CODE_PATTERN = re.compile(r"`([^`\n]+)`")
# A bullet that names a match mode or policy right after its path is trying to
# be an enforced rule; anything else is prose and stays a constraint.
ATTEMPTED_RULE = re.compile(r"^`[^`]+`\s+(?:\S+\s+)?(exact|prefix|glob|deny|approval-required)\b")
PROTECTED_PATH_BULLET = re.compile(
    r"^`([^`]+)`\s+(exact|prefix|glob)\s+(deny|approval-required)(?:\s+[—–-]+\s+(.+))?$"
)
CONTEXT_FIELDS = (
    ("Purpose:", "purpose"),
    ("Repository class:", "repository_class"),
    ("Risk tier:", "risk_tier"),
    ("Runtime/dependency role:", "dependency_role"),
    ("CI policy:", "ci_policy"),
)

NodeFactory = Callable[..., dict[str, Any]]
EdgeFactory = Callable[..., dict[str, Any]]


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", value.lower()).strip("-_")
    return cleaned or "unnamed"


def _digest(value: str, length: int = 8) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:length]


def _path_id(prefix: str, value: str) -> str:
    return f"{prefix}.{_slug(value.replace('/', '-'))[:80]}-{_digest(value)}"


def _edge_id(edge_type: str, source: str, target: str) -> str:
    return f"edge.{edge_type}-{_slug(source)[:60]}-{_digest(source + '>' + target, 12)}"


def _read(root: Path, relative: str) -> str | None:
    try:
        path = safe_repo_path(root, relative)
    except ValueError:
        return None
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _field(text: str, label: str) -> str | None:
    match = re.search(rf"^{re.escape(label)}[ \t]*(.+?)[ \t]*$", text, flags=re.MULTILINE)
    if not match or PLACEHOLDER_PATTERN.search(match.group(1)):
        return None
    return match.group(1)


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^##[ \t]+{re.escape(heading)}[ \t]*$", text, flags=re.MULTILINE | re.IGNORECASE)
    if not match:
        return ""
    rest = text[match.end():]
    end = re.search(r"^#{1,2}[ \t]", rest, flags=re.MULTILINE)
    return rest[: end.start()] if end else rest


def _table(section: str) -> list[dict[str, str]]:
    lines = [line.strip() for line in section.splitlines() if line.strip().startswith("|")]
    if len(lines) < 2:
        return []

    def cells(line: str) -> list[str]:
        return [cell.strip() for cell in line.strip("|").split("|")]

    header = [cell.lower() for cell in cells(lines[0])]
    rows: list[dict[str, str]] = []
    for line in lines[1:]:
        values = cells(line)
        if all(re.fullmatch(r":?-{2,}:?", value) for value in values if value):
            continue
        rows.append(dict(zip(header, values)))
    return rows


def _column(row: dict[str, str], *needles: str) -> str:
    for needle in needles:
        for key, value in row.items():
            if needle in key:
                return value
    return ""


def _cell_paths(cell: str) -> list[str]:
    spans = INLINE_CODE_PATTERN.findall(cell)
    if spans:
        return spans
    token = cell.strip()
    if token and " " not in token and ("/" in token or re.search(r"\.[A-Za-z0-9]+$", token)):
        return [token]
    return []


def context_fields(root: Path) -> tuple[str | None, dict[str, str]]:
    """Return the CONTEXT.md project title and filled-in project attributes."""
    text = _read(root, "CONTEXT.md") or ""
    attributes = {key: value for label, key in CONTEXT_FIELDS if (value := _field(text, label))}
    return _field(text, "Project:"), attributes


def stage_contracts(root: Path) -> list[dict[str, Any]]:
    """Parse every ``stages/NN-name/CONTEXT.md`` contract."""
    try:
        base = safe_repo_path(root, STAGES_ROOT)
    except ValueError:
        return []
    if not base.is_dir():
        return []
    contracts: list[dict[str, Any]] = []
    for directory in sorted(base.iterdir()):
        match = STAGE_DIR_PATTERN.match(directory.name)
        stage_rel = f"{STAGES_ROOT}/{directory.name}"
        text = _read(root, f"{stage_rel}/CONTEXT.md") if match else None
        if text is None:
            continue
        title = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), directory.name)
        inputs = [
            {**_resolve(root, stage_rel, raw), "section": _column(row, "section", "scope")}
            for row in _table(_section(text, "Inputs"))
            for raw in _cell_paths(_column(row, "file", "location"))
        ]
        outputs = [
            {**_resolve(root, stage_rel, raw), "artifact": _column(row, "artifact")}
            for row in _table(_section(text, "Outputs"))
            for raw in _cell_paths(_column(row, "location", "file"))
        ]
        output_dir = directory / "output"
        present = sorted(
            path.name for path in output_dir.iterdir()
            if path.is_file() and not path.name.startswith(".")
        ) if output_dir.is_dir() and not output_dir.is_symlink() else []
        contracts.append({
            "name": directory.name,
            "order": int(match.group(1)),
            "path": stage_rel,
            "context": f"{stage_rel}/CONTEXT.md",
            "title": title,
            "inputs": inputs,
            "outputs": outputs,
            "outputs_present": present,
        })
    return contracts


def _resolve(root: Path, stage_rel: str, raw: str) -> dict[str, Any]:
    value = raw.strip()
    if value.startswith("/") or "://" in value:
        return {"raw": raw, "path": None, "error": "absolute or external path"}
    joined = posixpath.normpath(posixpath.join(stage_rel, value))
    if not value.startswith(".") and not (root / joined).exists():
        repo_relative = posixpath.normpath(value)
        if (root / repo_relative).exists():
            joined = repo_relative
    if joined == ".." or joined.startswith("../"):
        return {"raw": raw, "path": None, "error": "path escapes the repository"}
    try:
        resolved = safe_repo_path(root, joined)
    except ValueError as exc:
        return {"raw": raw, "path": None, "error": str(exc)}
    pattern = "[" in joined
    return {
        "raw": raw,
        "path": joined,
        "pattern": pattern,
        "exists": None if pattern else resolved.exists(),
        "layer": 4 if "output" in joined.split("/") else 3,
    }


def structure_input_paths(root: Path) -> tuple[set[str], set[str]]:
    """Content and existence paths whose change makes the graph stale."""
    content: set[str] = set()
    existence: set[str] = set()
    for contract in stage_contracts(root):
        content.add(contract["context"])
        for item in [*contract["inputs"], *contract["outputs"]]:
            if item.get("path") and not item.get("pattern"):
                existence.add(item["path"])
        existence.update(f"{contract['path']}/output/{name}" for name in contract["outputs_present"])
    return content, existence


def structure_graph(
    root: Path,
    project_id: str,
    *,
    node: NodeFactory,
    edge: EdgeFactory,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Nodes, edges and unresolved node ids for CONTEXT.md and pipeline stages."""
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}
    unresolved: list[str] = []

    def add_edge(edge_type: str, source: str, target: str, origin_path: str, attributes: dict[str, Any] | None = None) -> None:
        value = edge(_edge_id(edge_type, source, target), edge_type, source, target, origin_kind="observed", origin_path=origin_path)
        if attributes:
            value["attributes"] = attributes
        edges.setdefault(value["id"], value)

    def add_unresolved(key: str, title: str, status: str, origin_path: str, attributes: dict[str, Any]) -> None:
        node_id = _path_id("unresolved", key)
        nodes.setdefault(node_id, node(node_id, "unresolved", title[:240], status=status, origin_kind="observed", origin_path=origin_path, attributes=attributes))
        add_edge("contains", project_id, node_id, origin_path)
        unresolved.append(node_id)

    _protected_state(root, project_id, nodes, node, add_edge, add_unresolved)

    contracts = stage_contracts(root)
    stage_ids = {contract["path"]: f"stage.pipeline-{_slug(contract['name'])}" for contract in contracts}
    for contract in contracts:
        stage_id = stage_ids[contract["path"]]
        origin = contract["context"]
        nodes[stage_id] = node(
            stage_id,
            "stage",
            contract["title"][:240],
            status="pending",
            origin_kind="authored",
            origin_path=origin,
            attributes={
                "pipeline": True,
                "order": contract["order"],
                "context": origin,
                "output_state": "complete" if contract["outputs_present"] else "pending",
                "outputs_present": contract["outputs_present"],
            },
        )
        add_edge("contains", project_id, stage_id, origin)

        for relation, items in (("requires", contract["inputs"]), ("produces", contract["outputs"])):
            for item in items:
                path = item.get("path")
                if path is None:
                    add_unresolved(
                        f"{origin}:{item['raw']}",
                        f"Stage {relation[:-1] if relation.endswith('s') else relation} outside repository: {item['raw']}",
                        "open",
                        origin,
                        {"path": item["raw"], "reason": item["error"]},
                    )
                    continue
                artifact_id = _path_id("artifact", path)
                nodes.setdefault(artifact_id, node(
                    artifact_id,
                    "artifact",
                    path,
                    status="observed" if item["exists"] is not False else "missing",
                    origin_kind="observed",
                    origin_path=path,
                    attributes={"path": path, "layer": item["layer"], "pattern": item["pattern"]},
                ))
                if relation == "requires":
                    add_edge("requires", stage_id, artifact_id, origin, {"section": item["section"]} if item["section"] else None)
                    if item["exists"] is False:
                        add_unresolved(f"{path}:missing", f"Missing stage input: {path}", "open", origin, {"path": path, "reason": "stage input does not exist"})
                    upstream = next(
                        (stage_ids[other] for other in stage_ids if other != contract["path"] and (path + "/").startswith(f"{other}/output/")),
                        None,
                    )
                    if upstream:
                        add_edge("depends_on", stage_id, upstream, origin)
                else:
                    add_edge("produces", stage_id, artifact_id, origin)

    return list(nodes.values()), list(edges.values()), unresolved


def _protected_state(root, project_id, nodes, node, add_edge, add_unresolved) -> None:
    text = _read(root, "CONTEXT.md")
    if text is None:
        return
    for line in _section(text, "Protected state").splitlines():
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue
        bullet = stripped[2:].strip()
        if not bullet or PLACEHOLDER_PATTERN.search(bullet):
            continue
        if ATTEMPTED_RULE.match(bullet):
            match = PROTECTED_PATH_BULLET.match(bullet)
            if not match:
                add_unresolved(
                    f"CONTEXT.md:protected:{bullet}",
                    f"Malformed protected-state bullet: {bullet}",
                    "blocking",
                    "CONTEXT.md",
                    {"reason": "expected `path` <exact|prefix|glob> <deny|approval-required> [- description]"},
                )
                continue
            path, mode, policy, description = match.groups()
            node_id = f"protected_resource.{_slug(path.replace('/', '-'))}"
            if node_id in nodes:
                node_id = _path_id("protected_resource", path)
            attributes = {"path": path, "match": mode, "policy": policy}
            if description:
                attributes["description"] = description.strip()
            nodes[node_id] = node(node_id, "protected_resource", (description or path).strip()[:240], status="observed", origin_kind="authored", origin_path="CONTEXT.md", attributes=attributes)
        else:
            node_id = _path_id("constraint", f"protected-state:{bullet}")
            nodes[node_id] = node(node_id, "constraint", bullet[:240], status="observed", origin_kind="authored", origin_path="CONTEXT.md", attributes={"kind": "protected-state"})
        add_edge("contains", project_id, node_id, "CONTEXT.md")
