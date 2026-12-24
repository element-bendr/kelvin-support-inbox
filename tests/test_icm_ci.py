from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from icm_ci import canonical_graph_detected


class ICMCITests(unittest.TestCase):
    def test_no_canonical_graph_files_means_ci_can_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            self.assertFalse(canonical_graph_detected(root))

    def test_partial_graph_store_is_detected_for_fail_closed_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            (base / "nodes.jsonl").write_text("", encoding="utf-8")
            self.assertTrue(canonical_graph_detected(root))

    def test_complete_graph_store_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / ".icm/graph"
            base.mkdir(parents=True)
            for name in ("nodes.jsonl", "edges.jsonl", "schema-version.json"):
                (base / name).write_text("{}\n", encoding="utf-8")
            self.assertTrue(canonical_graph_detected(root))


if __name__ == "__main__":
    unittest.main()
