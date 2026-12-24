from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_source_state import (
    SourceStateError,
    build_source_state,
    graph_fingerprint,
    load_source_state,
    write_source_state,
)


class SourceStateTests(unittest.TestCase):
    def test_graph_fingerprint_is_key_order_independent(self):
        first = {
            "schema_version": 1,
            "nodes": [{"id": "project.demo", "type": "project"}],
            "edges": [],
        }
        second = {
            "edges": [],
            "nodes": [{"type": "project", "id": "project.demo"}],
            "schema_version": 1,
        }
        self.assertEqual(graph_fingerprint(first), graph_fingerprint(second))

    def test_source_state_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            graph = {"schema_version": 1, "nodes": [], "edges": []}
            state = build_source_state(
                audit_contract_version=1,
                input_fingerprint="a" * 64,
                graph=graph,
            )
            self.assertTrue(write_source_state(root, state))
            self.assertFalse(write_source_state(root, state))
            self.assertEqual(load_source_state(root), state)

    def test_malformed_source_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".icm/state/source.json"
            path.parent.mkdir(parents=True)
            path.write_text("{broken}\n", encoding="utf-8")
            with self.assertRaisesRegex(SourceStateError, "invalid JSON"):
                load_source_state(root)

    def test_invalid_fingerprint_shape_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".icm/state/source.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "schema_version": 1,
                "audit_contract_version": 1,
                "input_fingerprint": "short",
                "graph_fingerprint": "b" * 64,
            }), encoding="utf-8")
            with self.assertRaisesRegex(SourceStateError, "input_fingerprint"):
                load_source_state(root)


if __name__ == "__main__":
    unittest.main()
