from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_context import (
    ContextError,
    MAX_CONTEXT_NODES,
    build_context_manifest,
    compact_context_manifest,
    graph_neighborhood,
    resolve_subject,
)


def node(node_id: str, node_type: str, *, status: str | None = None, path: str | None = None, attributes=None):
    origin = {"kind": "authored"}
    if path is not None:
        origin["path"] = path
    else:
        origin["ref"] = "test"
    value = {
        "schema_version": 1,
        "id": node_id,
        "type": node_type,
        "title": node_id,
        "origin": origin,
        "attributes": attributes or {},
    }
    if status is not None:
        value["status"] = status
    return value


def edge(edge_id: str, edge_type: str, source: str, target: str):
    return {
        "schema_version": 1,
        "id": edge_id,
        "type": edge_type,
        "from": source,
        "to": target,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {},
    }


class ContextManifestTests(unittest.TestCase):
    def graph(self):
        return {
            "schema_version": 1,
            "nodes": [
                node("project.demo", "project", status="active", path="README.md"),
                node("workflow.demo", "workflow", status="active", path="workflow/state.json"),
                node("stage.demo", "stage", status="active", path="workflow/context.md"),
                node("task.fix-nav", "task", status="active", path="workflow/context.md"),
                node("decision.mobile", "decision", status="accepted", path="decision.md"),
                node("constraint.no-overflow", "constraint", status="active", path="constraint.md"),
                node("artifact.nav", "artifact", status="active", attributes={"path": "src/nav.ts"}),
                node("acceptance.mobile", "acceptance_criterion", status=None, path="acceptance.md"),
                node(
                    "evidence.mobile",
                    "evidence",
                    status="verified",
                    path=".icm/generated/HANDOFF.md",
                ),
                node(
                    "protected.shell",
                    "protected_resource",
                    status="protected",
                    path="AGENTS.md",
                    attributes={"path": "src/shell", "policy": "approval-required"},
                ),
                node(
                    "unresolved.nav",
                    "unresolved",
                    status="blocking",
                    attributes={"sources": ["problem.md"]},
                ),
            ],
            "edges": [
                edge("edge.project-workflow", "contains", "project.demo", "workflow.demo"),
                edge("edge.workflow-stage", "contains", "workflow.demo", "stage.demo"),
                edge("edge.stage-task", "contains", "stage.demo", "task.fix-nav"),
                edge("edge.task-decision", "implements", "task.fix-nav", "decision.mobile"),
                edge("edge.task-constraint", "requires", "task.fix-nav", "constraint.no-overflow"),
                edge("edge.task-artifact", "modifies", "task.fix-nav", "artifact.nav"),
                edge("edge.task-acceptance", "requires", "task.fix-nav", "acceptance.mobile"),
                edge("edge.evidence-acceptance", "satisfies", "evidence.mobile", "acceptance.mobile"),
                edge("edge.constraint-protected", "protects", "constraint.no-overflow", "protected.shell"),
                edge("edge.unresolved-task", "blocks", "unresolved.nav", "task.fix-nav"),
            ],
        }

    def test_idle_project_fallback_manifest_and_compact_mode(self):
        graph = {"schema_version": 1, "nodes": [node("project.idle", "project", path="README.md")], "edges": []}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "README.md").write_text("idle\n", encoding="utf-8")
            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch("icm_context.load_source_state", return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64}),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root)
            self.assertEqual((manifest["status"], manifest["subject_kind"], manifest["mode"]), ("PASS", "project", "project-idle"))
            compact = compact_context_manifest(manifest)
            self.assertEqual(compact["subject_kind"], "project")
            self.assertEqual(compact["mode"], "project-idle")

    def test_explicit_project_subject_works(self):
        graph = {"schema_version": 1, "nodes": [node("project.demo", "project")], "edges": []}
        self.assertEqual(resolve_subject(graph, "project.demo"), "project.demo")

    def test_active_workflow_remains_execution_mode(self):
        graph = self.graph()
        for item in graph["nodes"]:
            if item["type"] in {"task", "stage"}:
                item["status"] = "completed"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch("icm_context.load_source_state", return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64}),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root)
        self.assertEqual(manifest["subject"], "workflow.demo")
        self.assertEqual(manifest["subject_kind"], "workflow")
        self.assertEqual(manifest["mode"], "execution")
        self.assertEqual(compact_context_manifest(manifest)["mode"], "execution")

    def test_ambiguous_active_subjects_still_raise(self):
        graph = self.graph()
        graph["nodes"].append(node("task.other", "task", status="active"))
        with self.assertRaisesRegex(ContextError, "ambiguous active task"):
            resolve_subject(graph)

    def test_non_execution_subject_is_rejected_with_allowed_types(self):
        with self.assertRaisesRegex(ContextError, "workflow/stage/task/project"):
            resolve_subject(self.graph(), "decision.mobile")

    def test_project_neighbors_truncate_deterministically(self):
        graph = {"schema_version": 1, "nodes": [node("project.demo", "project")], "edges": []}
        prioritized = ["decision", "workflow", "stage", "task", "artifact"]
        for node_type in prioritized:
            child = f"{node_type}.priority"
            graph["nodes"].append(node(child, node_type))
            graph["edges"].append(edge(f"edge.{child}", "contains", "project.demo", child))
        for index in range(MAX_CONTEXT_NODES + 1):
            child = f"other.{index:03d}"
            graph["nodes"].append(node(child, "other"))
            graph["edges"].append(edge(f"edge.{child}", "contains", "project.demo", child))
        first = graph_neighborhood(graph, "project.demo")
        second = graph_neighborhood(graph, "project.demo")
        self.assertEqual(first, second)
        self.assertEqual(len(first["node_ids"]), MAX_CONTEXT_NODES)
        self.assertEqual(first["truncated"], {"omitted": 7})
        self.assertIn("project.demo", first["node_ids"])
        for node_type in prioritized:
            self.assertIn(f"{node_type}.priority", first["node_ids"])
        self.assertIn("other.000", first["node_ids"])
        self.assertNotIn("other.064", first["node_ids"])
        compact = compact_context_manifest({"schema_version": 1, "subject": "project.demo", "subject_kind": "project", "mode": "project-idle", "truncated": first["truncated"], "items": [], "bootstrap_sources": [], "blocking_unresolved": [], "budget": {}})
        self.assertEqual(compact["truncated"], {"omitted": 7})

    def test_resolve_subject_prefers_unique_active_task(self):
        self.assertEqual(resolve_subject(self.graph()), "task.fix-nav")

    def test_ambiguous_active_task_requires_explicit_subject(self):
        graph = self.graph()
        graph["nodes"].append(node("task.other", "task", status="active"))
        with self.assertRaisesRegex(ContextError, "ambiguous active task"):
            resolve_subject(graph)

    def test_neighborhood_is_graph_bounded_and_policy_relevant(self):
        result = graph_neighborhood(self.graph(), "task.fix-nav")
        selected = set(result["node_ids"])
        self.assertTrue(
            {
                "task.fix-nav",
                "stage.demo",
                "workflow.demo",
                "project.demo",
                "decision.mobile",
                "constraint.no-overflow",
                "artifact.nav",
                "acceptance.mobile",
                "evidence.mobile",
                "protected.shell",
                "unresolved.nav",
            }.issubset(selected)
        )
        self.assertLessEqual(len(selected), MAX_CONTEXT_NODES)

    def test_node_limit_fails_instead_of_silent_truncation(self):
        graph = {
            "schema_version": 1,
            "nodes": [node("task.root", "task", status="active")],
            "edges": [],
        }
        for index in range(MAX_CONTEXT_NODES):
            dep_id = f"dependency.dep-{index}"
            graph["nodes"].append(node(dep_id, "dependency"))
            graph["edges"].append(
                edge(f"edge.dep-{index}", "depends_on", "task.root", dep_id)
            )
        with self.assertRaisesRegex(ContextError, "context neighborhood exceeds"):
            graph_neighborhood(graph, "task.root")

    def test_manifest_excludes_generated_projection_and_preserves_blocker(self):
        graph = self.graph()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "src").mkdir()
            (root / "workflow").mkdir()
            (root / ".icm/generated").mkdir(parents=True)
            for relative, text in {
                "README.md": "demo\n",
                "workflow/state.json": "{}\n",
                "workflow/context.md": "context\n",
                "decision.md": "same durable content\n",
                "constraint.md": "constraint\n",
                "src/nav.ts": "export const nav = true;\n",
                "acceptance.md": "acceptance\n",
                "AGENTS.md": "policy\n",
                "problem.md": "blocking issue\n",
                ".icm/generated/HANDOFF.md": "generated duplicate view\n",
            }.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

            validation = {
                "status": "FAIL",
                "diagnostics": [
                    {
                        "severity": "FAIL",
                        "code": "graph.unresolved-blocking",
                        "subject": "unresolved.nav",
                        "message": "blocking unresolved project state",
                    },
                    {
                        "severity": "FAIL",
                        "code": "projection.drift",
                        "subject": ".icm/generated/HANDOFF.md",
                        "message": "generated projection differs",
                    },
                ],
            }
            source_state = {
                "graph_fingerprint": "a" * 64,
                "input_fingerprint": "b" * 64,
            }
            with (
                patch("icm_context.validate_repository", return_value=validation),
                patch("icm_context.load_graph", return_value=graph),
                patch("icm_context.load_source_state", return_value=source_state),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch(
                    "icm_context.git_output",
                    return_value="git@github.com:element-bendr/demo.git",
                ),
            ):
                manifest = build_context_manifest(root)

            self.assertEqual(manifest["status"], "BLOCKED")
            self.assertEqual(manifest["repository"], "element-bendr/demo")
            self.assertEqual(manifest["subject"], "task.fix-nav")
            self.assertIn("unresolved.nav", manifest["blocking_unresolved"])
            source_paths = {item["path"] for item in manifest["sources"]}
            self.assertNotIn(".icm/generated/HANDOFF.md", source_paths)
            self.assertEqual(
                manifest["excluded"][0]["pattern"],
                ".icm/generated/*.md",
            )

    def test_fatal_graph_or_source_validation_blocks_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            validation = {
                "status": "FAIL",
                "diagnostics": [
                    {
                        "severity": "FAIL",
                        "code": "graph.source-stale",
                        "subject": ".icm/graph",
                        "message": "stale",
                    }
                ],
            }
            with patch("icm_context.validate_repository", return_value=validation):
                with self.assertRaisesRegex(ContextError, "not context-safe"):
                    build_context_manifest(root)

    def test_exact_duplicate_sources_are_marked_once_for_budgeting(self):
        graph = self.graph()
        graph["nodes"].append(
            node("decision.duplicate", "decision", status="accepted", path="duplicate.md")
        )
        graph["edges"].append(
            edge("edge.task-duplicate", "implements", "task.fix-nav", "decision.duplicate")
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "src").mkdir()
            (root / "workflow").mkdir()
            for relative, text in {
                "README.md": "demo\n",
                "workflow/state.json": "{}\n",
                "workflow/context.md": "context\n",
                "decision.md": "same durable content\n",
                "duplicate.md": "same durable content\n",
                "constraint.md": "constraint\n",
                "src/nav.ts": "export const nav = true;\n",
                "acceptance.md": "acceptance\n",
                "AGENTS.md": "policy\n",
                "problem.md": "blocking issue\n",
            }.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

            with (
                patch(
                    "icm_context.validate_repository",
                    return_value={
                        "status": "PASS",
                        "diagnostics": [],
                    },
                ),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={
                        "graph_fingerprint": "a" * 64,
                        "input_fingerprint": "b" * 64,
                    },
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch(
                    "icm_context.git_output",
                    return_value="https://github.com/element-bendr/demo.git",
                ),
            ):
                manifest = build_context_manifest(root, subject="task.fix-nav")

            duplicates = [
                item
                for item in manifest["sources"]
                if item.get("duplicate_of") is not None
            ]
            self.assertEqual(len(duplicates), 1)
            self.assertEqual(
                {item["path"] for item in manifest["sources"] if item["sha256"] == duplicates[0]["sha256"]},
                {"decision.md", "duplicate.md"},
            )

    def test_stage_context_attribute_is_a_source_reference(self):
        graph = {
            "schema_version": 1,
            "nodes": [
                node(
                    "stage.demo",
                    "stage",
                    status="active",
                    attributes={"context": "workflow/active/demo/CONTEXT.md"},
                ),
            ],
            "edges": [],
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            context_path = root / "workflow/active/demo/CONTEXT.md"
            context_path.parent.mkdir(parents=True)
            context_path.write_text("# Demo stage contract\n", encoding="utf-8")

            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64},
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root, subject="stage.demo")

            stage = next(item for item in manifest["items"] if item["node_id"] == "stage.demo")
            self.assertEqual(stage["source_refs"], ["workflow/active/demo/CONTEXT.md"])
            self.assertEqual(
                {item["path"] for item in manifest["sources"]},
                {"workflow/active/demo/CONTEXT.md"},
            )

    def test_oversized_attributes_are_not_inlined_wholesale(self):
        graph = self.graph()
        target = next(item for item in graph["nodes"] if item["id"] == "artifact.nav")
        target["attributes"] = {
            "path": "src/nav.ts",
            "large_payload": "x" * 5000,
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "src").mkdir()
            (root / "workflow").mkdir()
            for relative, text in {
                "README.md": "demo\n",
                "workflow/state.json": "{}\n",
                "workflow/context.md": "context\n",
                "decision.md": "decision\n",
                "constraint.md": "constraint\n",
                "src/nav.ts": "export const nav = true;\n",
                "acceptance.md": "acceptance\n",
                "AGENTS.md": "policy\n",
                "problem.md": "blocking issue\n",
            }.items():
                p = root / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")

            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64},
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root, subject="task.fix-nav")

            artifact = next(item for item in manifest["items"] if item["node_id"] == "artifact.nav")
            self.assertTrue(artifact["attributes"]["_omitted"])
            self.assertEqual(artifact["attributes"]["path"], "src/nav.ts")
            self.assertNotIn("large_payload", artifact["attributes"])

    def test_stage_outputs_and_upstream_stage_are_on_demand(self):
        graph = {
            "schema_version": 1,
            "nodes": [
                node("project.demo", "project", status="active", path="README.md"),
                node("workflow.demo", "workflow", status="active", path="workflow/state.json"),
                node(
                    "stage.upstream",
                    "stage",
                    status="certified",
                    attributes={"context": "workflow/upstream.md"},
                ),
                node(
                    "stage.current",
                    "stage",
                    status="active",
                    attributes={"context": "workflow/current.md"},
                ),
                node("artifact.input", "artifact", status="present", path="src/input.ts"),
                node("artifact.output", "artifact", status="present", path="src/output.ts"),
            ],
            "edges": [
                edge("edge.project-workflow", "contains", "project.demo", "workflow.demo"),
                edge("edge.workflow-upstream", "contains", "workflow.demo", "stage.upstream"),
                edge("edge.workflow-current", "contains", "workflow.demo", "stage.current"),
                edge("edge.current-upstream", "depends_on", "stage.current", "stage.upstream"),
                edge("edge.current-input", "depends_on", "stage.current", "artifact.input"),
                edge("edge.current-output", "produces", "stage.current", "artifact.output"),
            ],
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "workflow").mkdir()
            (root / "src").mkdir()
            for relative, text in {
                "README.md": "readme\n",
                "workflow/state.json": "{}\n",
                "workflow/upstream.md": "# Upstream\n" + "u" * 400,
                "workflow/current.md": "# Current\n" + "c" * 400,
                "src/input.ts": "i" * 400,
                "src/output.ts": "o" * 5000,
            }.items():
                p = root / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")

            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64},
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root, subject="stage.current")

            items = {item["node_id"]: item for item in manifest["items"]}
            self.assertEqual(items["stage.current"]["source_load"], "bootstrap")
            self.assertEqual(
                items["stage.current"]["bootstrap_source_refs"],
                ["workflow/current.md"],
            )
            self.assertEqual(items["artifact.input"]["source_load"], "on_demand")
            self.assertEqual(items["artifact.input"]["bootstrap_source_refs"], [])
            self.assertEqual(items["stage.upstream"]["source_load"], "on_demand")
            self.assertEqual(items["stage.upstream"]["bootstrap_source_refs"], [])
            self.assertEqual(items["artifact.output"]["source_load"], "on_demand")
            self.assertEqual(items["artifact.output"]["bootstrap_source_refs"], [])

            bootstrap_paths = {item["path"] for item in manifest["bootstrap_sources"]}
            self.assertEqual(bootstrap_paths, {"workflow/current.md"})
            self.assertLess(
                manifest["budget"]["estimated_tokens_if_bootstrap_sources_loaded"],
                manifest["budget"]["estimated_tokens_if_all_text_sources_loaded"],
            )

    def test_direct_modifies_target_remains_bootstrap(self):
        graph = {
            "schema_version": 1,
            "nodes": [
                node(
                    "task.edit",
                    "task",
                    status="active",
                    attributes={"context": "workflow/task.md"},
                ),
                node("artifact.target", "artifact", status="present", path="src/target.ts"),
                node("artifact.dep", "artifact", status="present", path="src/dep.ts"),
            ],
            "edges": [
                edge("edge.edit-target", "modifies", "task.edit", "artifact.target"),
                edge("edge.edit-dep", "depends_on", "task.edit", "artifact.dep"),
            ],
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "workflow").mkdir()
            (root / "src").mkdir()
            (root / "workflow/task.md").write_text("# Task\n", encoding="utf-8")
            (root / "src/target.ts").write_text("target\n", encoding="utf-8")
            (root / "src/dep.ts").write_text("d" * 5000, encoding="utf-8")

            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64},
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                manifest = build_context_manifest(root, subject="task.edit")

            items = {item["node_id"]: item for item in manifest["items"]}
            self.assertEqual(items["artifact.target"]["source_load"], "bootstrap")
            self.assertEqual(items["artifact.target"]["bootstrap_source_refs"], ["src/target.ts"])
            self.assertEqual(items["artifact.dep"]["source_load"], "on_demand")
            self.assertEqual(items["artifact.dep"]["bootstrap_source_refs"], [])
            self.assertNotIn(
                "src/dep.ts",
                {item["path"] for item in manifest["bootstrap_sources"]},
            )

    def test_compact_manifest_is_bounded_runtime_projection(self):
        graph = self.graph()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / "src").mkdir()
            (root / "workflow").mkdir()
            for relative, text in {
                "README.md": "demo\n",
                "workflow/state.json": "{}\n",
                "workflow/context.md": "context\n",
                "decision.md": "decision\n",
                "constraint.md": "constraint\n",
                "src/nav.ts": "export const nav = true;\n",
                "acceptance.md": "acceptance\n",
                "AGENTS.md": "policy\n",
                "problem.md": "blocking issue\n",
            }.items():
                p = root / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")

            with (
                patch("icm_context.validate_repository", return_value={"status": "PASS", "diagnostics": []}),
                patch("icm_context.load_graph", return_value=graph),
                patch(
                    "icm_context.load_source_state",
                    return_value={"graph_fingerprint": "a" * 64, "input_fingerprint": "b" * 64},
                ),
                patch("icm_context.current_commit", return_value="c" * 40),
                patch("icm_context.git_output", return_value="git@github.com:element-bendr/demo.git"),
            ):
                full = build_context_manifest(root, subject="task.fix-nav")
                compact = compact_context_manifest(full)

            self.assertEqual(compact["subject"], full["subject"])
            self.assertNotIn("edges", compact)
            self.assertNotIn("sources", compact)
            self.assertNotIn("items", compact)
            self.assertIn("routes", compact)
            self.assertIn("bootstrap", compact["routes"])
            self.assertIn("on_demand", compact["routes"])
            self.assertEqual(
                sorted(compact["budget"]),
                [
                    "estimated_compact_manifest_tokens",
                    "estimated_tokens_if_bootstrap_sources_loaded",
                ],
            )
            self.assertGreater(compact["budget"]["estimated_compact_manifest_tokens"], 0)
            self.assertEqual(
                compact["budget"]["estimated_tokens_if_bootstrap_sources_loaded"],
                full["budget"]["estimated_tokens_if_bootstrap_sources_loaded"],
            )
            for source in compact["bootstrap_sources"]:
                self.assertEqual(sorted(source), ["path", "sha256"])
            reconstructed = set()
            for load, by_type in compact["routes"].items():
                for node_type, by_status in by_type.items():
                    for status_key, entries in by_status.items():
                        status = None if status_key == "__none__" else status_key
                        for entry in entries:
                            if isinstance(entry, str):
                                node_id = entry
                                refs = ()
                            else:
                                node_id = entry["id"]
                                if "ref" in entry:
                                    refs = (entry["ref"],)
                                else:
                                    refs = tuple(entry.get("refs", []))
                            reconstructed.add((node_id, node_type, status, load, refs))

            expected = {
                (
                    item["node_id"],
                    item["type"],
                    item.get("status"),
                    item["source_load"],
                    tuple(item.get("source_refs", [])),
                )
                for item in full["items"]
            }
            self.assertEqual(reconstructed, expected)
            full_chars = len(__import__("json").dumps(full, sort_keys=True))
            compact_chars = len(__import__("json").dumps(compact, sort_keys=True))
            self.assertLess(compact_chars, full_chars)

    def test_manifest_is_deterministic_for_same_inputs(self):
        graph = self.graph()
        first = graph_neighborhood(graph, "task.fix-nav")
        second = graph_neighborhood(graph, "task.fix-nav")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
