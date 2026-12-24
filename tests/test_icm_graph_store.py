from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from icm_graph_store import GraphStoreError, load_graph, replace_graph, write_graph
from icm_io import RepositoryPathError


def node(node_id: str) -> dict:
    return {
        "schema_version": 1,
        "id": node_id,
        "type": node_id.split(".", 1)[0],
        "title": node_id,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {},
    }


def edge(edge_id: str, source: str, target: str) -> dict:
    return {
        "schema_version": 1,
        "id": edge_id,
        "type": "contains",
        "from": source,
        "to": target,
        "origin": {"kind": "authored", "ref": "test"},
        "attributes": {},
    }


class GraphStoreTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        return temp, Path(temp.name)

    def test_graph_store_rejects_symlinked_icm_escape(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            root = Path(tmp)
            outside = Path(outside_tmp)
            try:
                (root / ".icm").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            with self.assertRaises(RepositoryPathError):
                write_graph(root, nodes=[node("project.demo")], edges=[])

    def test_missing_store_loads_empty_graph(self):
        temp, root = self.make_root()
        try:
            graph = load_graph(root)
            self.assertEqual(graph, {"schema_version": 1, "nodes": [], "edges": []})
        finally:
            temp.cleanup()

    def test_write_and_load_are_stable_and_sorted(self):
        temp, root = self.make_root()
        try:
            graph = write_graph(
                root,
                nodes=[node("task.b"), node("project.a")],
                edges=[edge("edge.z", "project.a", "task.b")],
            )
            self.assertEqual([item["id"] for item in graph["nodes"]], ["project.a", "task.b"])
            before_nodes = (root / ".icm/graph/nodes.jsonl").read_bytes()
            before_edges = (root / ".icm/graph/edges.jsonl").read_bytes()

            graph2 = write_graph(root, nodes=reversed(graph["nodes"]), edges=graph["edges"])
            self.assertEqual(graph2, graph)
            self.assertEqual((root / ".icm/graph/nodes.jsonl").read_bytes(), before_nodes)
            self.assertEqual((root / ".icm/graph/edges.jsonl").read_bytes(), before_edges)
            self.assertEqual(load_graph(root), graph)
        finally:
            temp.cleanup()

    def test_different_existing_graph_rewrite_fails_closed_and_preserves_store(self):
        temp, root = self.make_root()
        try:
            original = write_graph(
                root,
                nodes=[node("project.a"), node("task.b")],
                edges=[edge("edge.a-b", "project.a", "task.b")],
            )
            before = {
                name: (root / ".icm/graph" / name).read_bytes()
                for name in ("nodes.jsonl", "edges.jsonl", "schema-version.json")
            }
            with self.assertRaisesRegex(GraphStoreError, "refusing to mutate existing canonical graph store"):
                write_graph(
                    root,
                    nodes=[node("project.a"), node("task.changed")],
                    edges=[edge("edge.a-changed", "project.a", "task.changed")],
                )
            self.assertEqual(load_graph(root), original)
            after = {
                name: (root / ".icm/graph" / name).read_bytes()
                for name in ("nodes.jsonl", "edges.jsonl", "schema-version.json")
            }
            self.assertEqual(after, before)
        finally:
            temp.cleanup()

    def test_failed_final_promotion_leaves_no_partial_store_or_stage(self):
        temp, root = self.make_root()
        try:
            with patch("icm_graph_store.os.replace", side_effect=OSError("simulated promotion failure")):
                with self.assertRaisesRegex(OSError, "simulated promotion failure"):
                    write_graph(
                        root,
                        nodes=[node("project.a"), node("task.b")],
                        edges=[edge("edge.a-b", "project.a", "task.b")],
                    )
            self.assertFalse((root / ".icm/graph").exists())
            icm_root = root / ".icm"
            stages = list(icm_root.glob(".graph-stage-*")) if icm_root.exists() else []
            self.assertEqual(stages, [])
        finally:
            temp.cleanup()

    def test_refresh_swap_failure_restores_original_graph(self):
        temp, root = self.make_root()
        try:
            original = write_graph(
                root,
                nodes=[node("project.a"), node("task.b")],
                edges=[edge("edge.a-b", "project.a", "task.b")],
            )

            import icm_graph_store
            real_replace = icm_graph_store._replace_path
            calls = {"count": 0}

            def flaky_replace(source, target):
                calls["count"] += 1
                if calls["count"] == 2:
                    raise OSError("simulated refresh promotion failure")
                return real_replace(source, target)

            with patch("icm_graph_store._replace_path", side_effect=flaky_replace):
                with self.assertRaisesRegex(OSError, "simulated refresh promotion failure"):
                    replace_graph(
                        root,
                        nodes=[node("project.a"), node("task.changed")],
                        edges=[edge("edge.a-changed", "project.a", "task.changed")],
                        expected_current=original,
                    )

            self.assertEqual(load_graph(root), original)
            icm_root = root / ".icm"
            self.assertEqual(list(icm_root.glob(".graph-refresh-stage-*")), [])
            self.assertEqual(list(icm_root.glob(".graph-refresh-backup-*")), [])
        finally:
            temp.cleanup()

    def test_jsonl_uses_one_canonical_record_per_line(self):
        temp, root = self.make_root()
        try:
            write_graph(root, nodes=[node("project.demo")], edges=[])
            line = (root / ".icm/graph/nodes.jsonl").read_text(encoding="utf-8").strip()
            parsed = json.loads(line)
            self.assertEqual(parsed["id"], "project.demo")
            self.assertNotIn("\n", line)
        finally:
            temp.cleanup()

    def test_duplicate_node_ids_fail_closed(self):
        temp, root = self.make_root()
        try:
            with self.assertRaisesRegex(GraphStoreError, "duplicate node id"):
                write_graph(root, nodes=[node("task.same"), node("task.same")], edges=[])
        finally:
            temp.cleanup()

    def test_duplicate_edge_ids_fail_closed(self):
        temp, root = self.make_root()
        try:
            e = edge("edge.same", "project.a", "task.b")
            with self.assertRaisesRegex(GraphStoreError, "duplicate edge id"):
                write_graph(root, nodes=[node("project.a"), node("task.b")], edges=[e, dict(e)])
        finally:
            temp.cleanup()

    def test_malformed_jsonl_fails_with_line_number(self):
        temp, root = self.make_root()
        try:
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            (base / "nodes.jsonl").write_text('{"id":"task.a"}\n{broken}\n', encoding="utf-8")
            (base / "edges.jsonl").write_text("", encoding="utf-8")
            (base / "schema-version.json").write_text(
                json.dumps({"graph_schema_version": 1, "storage_contract_version": 1}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GraphStoreError, "nodes.jsonl:2: invalid JSON"):
                load_graph(root)
        finally:
            temp.cleanup()

    def test_partial_store_fails_closed(self):
        temp, root = self.make_root()
        try:
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            (base / "nodes.jsonl").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(GraphStoreError, "incomplete graph store"):
                load_graph(root)
        finally:
            temp.cleanup()

    def test_merge_conflict_marker_in_store_fails_closed(self):
        temp, root = self.make_root()
        try:
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            (base / "nodes.jsonl").write_text("<<<<<<< HEAD\n", encoding="utf-8")
            (base / "edges.jsonl").write_text("", encoding="utf-8")
            (base / "schema-version.json").write_text(
                json.dumps({"graph_schema_version": 1, "storage_contract_version": 1}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GraphStoreError, "invalid JSON"):
                load_graph(root)
        finally:
            temp.cleanup()

    def test_unsupported_schema_version_fails_closed(self):
        temp, root = self.make_root()
        try:
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            (base / "nodes.jsonl").write_text("", encoding="utf-8")
            (base / "edges.jsonl").write_text("", encoding="utf-8")
            (base / "schema-version.json").write_text(
                json.dumps({"graph_schema_version": 99, "storage_contract_version": 1}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GraphStoreError, "unsupported graph schema version"):
                load_graph(root)
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
