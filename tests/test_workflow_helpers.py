from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_context import context_bundle
from workflow_new import create_workflow
from workflow_pin import pin_workflow


STAGE_TEMPLATE = """# <Stage Name>

## Inputs

- <required input>

## Objective

One primary deliverable.
"""
STATE_TEMPLATE = {
    "schema_version": 1,
    "workflow_id": "example-workflow",
    "title": "Example workflow",
    "status": "active",
    "active_stage": "01-example",
    "provenance": {"started_from_commit": None, "validated_commit": None},
    "stages": [{
        "id": "01-example",
        "status": "active",
        "context": "workflow/active/example-workflow/CONTEXT.md",
        "depends_on_stages": [],
        "depends_on": [],
        "outputs": [],
    }],
}


class HelperTests(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / "templates/icm").mkdir(parents=True)
        (root / "workflow/active").mkdir(parents=True)
        (root / "templates/icm/STAGE-CONTEXT.md").write_text(STAGE_TEMPLATE, encoding="utf-8")
        (root / "templates/icm/STATE.json").write_text(json.dumps(STATE_TEMPLATE), encoding="utf-8")
        for name in ["AGENTS.md", "CONTEXT.md", "HANDOFF.md"]:
            (root / name).write_text(f"# {name}\n", encoding="utf-8")
        return temp, root

    def add_workflow(self, root, workflow_id="demo", dependency="dep.txt"):
        folder = root / "workflow/active" / workflow_id
        folder.mkdir(parents=True)
        (folder / "CONTEXT.md").write_text("# stage\n", encoding="utf-8")
        (root / dependency).write_text("one\n", encoding="utf-8")
        state = {
            "schema_version": 1,
            "workflow_id": workflow_id,
            "title": workflow_id,
            "status": "active",
            "active_stage": "01",
            "stages": [{
                "id": "01",
                "status": "active",
                "context": f"workflow/active/{workflow_id}/CONTEXT.md",
                "depends_on_stages": [],
                "depends_on": [
                    {"path": dependency, "blob": None},
                    {"path": "AGENTS.md", "blob": None},
                ],
                "outputs": [],
            }],
        }
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
        (root / "workflow/index.json").write_text(json.dumps({"schema_version": 1, "primary": workflow_id}), encoding="utf-8")
        return folder / "state.json"

    def test_pin_dry_run_does_not_modify_state(self):
        temp, root = self.make_repo()
        try:
            state_path = self.add_workflow(root)
            before = state_path.read_text(encoding="utf-8")
            result = pin_workflow(root, write=False)
            self.assertEqual(len(result["changes"]), 2)
            self.assertEqual(state_path.read_text(encoding="utf-8"), before)
        finally:
            temp.cleanup()

    def test_pin_write_pins_blob_ids(self):
        temp, root = self.make_repo()
        try:
            state_path = self.add_workflow(root)
            result = pin_workflow(root, write=True)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(result["changes"]), 2)
            self.assertTrue(all(item["blob"] for item in state["stages"][0]["depends_on"]))
        finally:
            temp.cleanup()

    def test_pin_missing_dependency_fails_closed(self):
        temp, root = self.make_repo()
        try:
            state_path = self.add_workflow(root)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stages"][0]["depends_on"][0]["path"] = "missing.txt"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                pin_workflow(root, write=True)
        finally:
            temp.cleanup()

    def test_initializer_creates_structural_workflow(self):
        temp, root = self.make_repo()
        try:
            result = create_workflow(root, "new-work", "New Work")
            target = root / result["path"]
            self.assertTrue((target / "CONTEXT.md").is_file())
            self.assertTrue((target / "state.json").is_file())
            self.assertTrue((target / "output").is_dir())
            state = json.loads((target / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["active_stage"], "01-initial")
            index = json.loads((root / "workflow/index.json").read_text(encoding="utf-8"))
            self.assertEqual(index["primary"], "new-work")
        finally:
            temp.cleanup()

    def test_initializer_fails_if_target_exists(self):
        temp, root = self.make_repo()
        try:
            create_workflow(root, "new-work")
            with self.assertRaises(FileExistsError):
                create_workflow(root, "new-work")
        finally:
            temp.cleanup()

    def test_initializer_preserves_existing_primary(self):
        temp, root = self.make_repo()
        try:
            self.add_workflow(root, "existing")
            result = create_workflow(root, "second")
            self.assertEqual(result["primary"], "existing")
        finally:
            temp.cleanup()

    def test_context_bundle_is_bounded_ordered_and_deduplicated(self):
        temp, root = self.make_repo()
        try:
            self.add_workflow(root)
            result = context_bundle(root)
            self.assertEqual(result["paths"], [
                "AGENTS.md",
                "CONTEXT.md",
                "HANDOFF.md",
                "workflow/active/demo/CONTEXT.md",
                "dep.txt",
            ])
        finally:
            temp.cleanup()

    def test_context_bundle_fails_on_missing_declared_dependency(self):
        temp, root = self.make_repo()
        try:
            state_path = self.add_workflow(root)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stages"][0]["depends_on"][0]["path"] = "missing.txt"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                context_bundle(root)
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
