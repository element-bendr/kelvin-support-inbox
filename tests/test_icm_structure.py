from __future__ import annotations

import subprocess
import sys
import tempfile
import shutil
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from icm_audit import audit_input_fingerprint, audit_repository

GIT = ["git", "-c", "user.name=ICM Test", "-c", "user.email=icm-test@example.invalid", "-c", "commit.gpgsign=false"]

CONTEXT = """# Repository Context

Project: Animation Studio
Repository: owner/animation-studio
Purpose: Turn ideas into animated explainers

Repository class: client-code
Risk tier: medium
Runtime/dependency role: standalone
CI policy: optional

## Protected state

- secrets and credentials
- `migrations/` prefix approval-required — database migrations
- `deploy/prod.yml` exact deny
- `<project-specific protected state>`
"""

SCRIPT_STAGE = """# Stage 01: Script

## Inputs

| Source | File/Location | Section/Scope | Why |
|--------|--------------|---------------|-----|
| Reference | `references/hook-system.md` | "Hooks" section | Openers |

## Process

1. Write the script.

## Outputs

| Artifact | Location | Format |
|----------|----------|--------|
| Script | `output/[topic-slug]-script.md` | Markdown |
"""

SPEC_STAGE = """# Stage 02: Animation Specification

## Inputs

| Source | File/Location | Section/Scope | Why |
|--------|--------------|---------------|-----|
| Previous stage | `../01-script/output/` | Most recent script file (full) | The script to spec |
| Reference | `references/spec-format.md` | Full file | Contract format |
| Reference | `references/missing.md` | Full file | Not written yet |
| Shared | `../../shared/platform-specs.md` | "Resolution" section | Formats |
| User | Topic from the conversation | Full | Not a file |

## Process

1. Read the script.

## Outputs

| Artifact | Location | Format |
|----------|----------|--------|
| Animation spec | `output/[topic-slug]-spec.md` | Markdown |
"""


class PipelineStructureTests(unittest.TestCase):
    def make_repo(self) -> tuple[tempfile.TemporaryDirectory, Path]:
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name) / "studio"
        root.mkdir()
        shutil.copytree(ROOT / ".icm/schema", root / ".icm/schema")
        files = {
            "README.md": "# Animation Studio\n",
            "CONTEXT.md": CONTEXT,
            "shared/platform-specs.md": "# Platform specs\n",
            "stages/01-script/CONTEXT.md": SCRIPT_STAGE,
            "stages/01-script/references/hook-system.md": "# Hooks\n",
            "stages/01-script/output/.gitkeep": "",
            "stages/01-script/output/hello-script.md": "# Hello\n",
            "stages/02-spec/CONTEXT.md": SPEC_STAGE,
            "stages/02-spec/references/spec-format.md": "# Spec format\n",
            "stages/02-spec/output/.gitkeep": "",
            "stages/not-a-stage/CONTEXT.md": "# ignored\n",
        }
        for relative, content in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return temp, root

    def graph(self, root: Path) -> tuple[dict, dict[str, dict], list[dict]]:
        report = audit_repository(root)
        nodes = {node["id"]: node for node in report["graph"]["nodes"]}
        return report, nodes, report["graph"]["edges"]

    def edge(self, edges: list[dict], edge_type: str, source: str, target_path: str | None = None, target: str | None = None, nodes: dict | None = None) -> dict:
        for edge in edges:
            if edge["type"] != edge_type or edge["from"] != source:
                continue
            if target is not None and edge["to"] == target:
                return edge
            if target_path is not None and nodes is not None and nodes[edge["to"]]["attributes"].get("path") == target_path:
                return edge
        raise AssertionError(f"missing {edge_type} edge from {source} to {target or target_path}")

    def test_context_fields_become_project_attributes(self):
        temp, root = self.make_repo()
        with temp:
            _, nodes, _ = self.graph(root)
            project = nodes["project.animation-studio"]
            self.assertEqual(project["title"], "Animation Studio")
            self.assertEqual(project["attributes"]["purpose"], "Turn ideas into animated explainers")
            self.assertEqual(project["attributes"]["repository_class"], "client-code")
            self.assertEqual(project["attributes"]["risk_tier"], "medium")
            self.assertEqual(project["attributes"]["dependency_role"], "standalone")
            self.assertEqual(project["attributes"]["ci_policy"], "optional")

    def test_placeholder_context_fields_are_not_modelled(self):
        temp, root = self.make_repo()
        with temp:
            (root / "CONTEXT.md").write_text("Project: <replace-with-project-name>\nRisk tier: <low | medium | high>\n", encoding="utf-8")
            _, nodes, _ = self.graph(root)
            project = next(node for node in nodes.values() if node["type"] == "project")
            self.assertEqual(project["title"], "Animation Studio")
            self.assertNotIn("risk_tier", project["attributes"])

    def test_protected_state_bullets(self):
        temp, root = self.make_repo()
        with temp:
            report, nodes, edges = self.graph(root)
            protected = {node["attributes"]["path"]: node for node in nodes.values() if node["type"] == "protected_resource"}
            self.assertEqual(set(protected), {"migrations/", "deploy/prod.yml"})
            self.assertEqual(protected["migrations/"]["attributes"]["match"], "prefix")
            self.assertEqual(protected["migrations/"]["attributes"]["policy"], "approval-required")
            self.assertEqual(protected["deploy/prod.yml"]["attributes"]["policy"], "deny")
            constraints = [node["title"] for node in nodes.values() if node["type"] == "constraint"]
            self.assertEqual(constraints, ["secrets and credentials"])
            for node_id in [*(node["id"] for node in protected.values())]:
                self.edge(edges, "contains", "project.animation-studio", target=node_id)

    def test_backticked_prose_bullets_stay_constraints(self):
        temp, root = self.make_repo()
        with temp:
            text = CONTEXT.replace("- secrets and credentials", "- `main` and reviewed dotfile canon\n- `config/pricing.json` once live: price changes go through a PR")
            (root / "CONTEXT.md").write_text(text, encoding="utf-8")
            _, nodes, _ = self.graph(root)
            self.assertFalse([node for node in nodes.values() if node["type"] == "unresolved" and node.get("status") == "blocking"])
            constraints = sorted(node["title"] for node in nodes.values() if node["type"] == "constraint")
            self.assertEqual(constraints, ["`config/pricing.json` once live: price changes go through a PR", "`main` and reviewed dotfile canon"])

    def test_malformed_protected_path_bullet_blocks(self):
        temp, root = self.make_repo()
        with temp:
            (root / "CONTEXT.md").write_text(CONTEXT.replace("`deploy/prod.yml` exact deny", "`deploy/prod.yml` sometimes deny"), encoding="utf-8")
            report, nodes, _ = self.graph(root)
            blocking = [node for node in nodes.values() if node["type"] == "unresolved" and node.get("status") == "blocking"]
            self.assertEqual(len(blocking), 1, blocking)
            self.assertIn("deploy/prod.yml", blocking[0]["title"])

    def test_stages_become_pipeline_stage_nodes(self):
        temp, root = self.make_repo()
        with temp:
            _, nodes, edges = self.graph(root)
            script = nodes["stage.pipeline-01-script"]
            spec = nodes["stage.pipeline-02-spec"]
            self.assertEqual(script["title"], "Stage 01: Script")
            self.assertEqual(script["status"], "pending")
            self.assertEqual(script["attributes"]["output_state"], "complete")
            self.assertEqual(script["attributes"]["outputs_present"], ["hello-script.md"])
            self.assertEqual(spec["attributes"]["output_state"], "pending")
            self.assertEqual(spec["attributes"]["context"], "stages/02-spec/CONTEXT.md")
            self.assertEqual(spec["attributes"]["order"], 2)
            self.assertNotIn("stage.pipeline-not-a-stage", nodes)
            self.edge(edges, "contains", "project.animation-studio", target="stage.pipeline-01-script")

    def test_inputs_outputs_and_stage_handoff(self):
        temp, root = self.make_repo()
        with temp:
            _, nodes, edges = self.graph(root)
            spec = "stage.pipeline-02-spec"
            ref = self.edge(edges, "requires", spec, "stages/02-spec/references/spec-format.md", nodes=nodes)
            self.assertEqual(ref["attributes"]["section"], "Full file")
            self.assertEqual(nodes[ref["to"]]["attributes"]["layer"], 3)
            shared = self.edge(edges, "requires", spec, "shared/platform-specs.md", nodes=nodes)
            self.assertEqual(shared["attributes"]["section"], '"Resolution" section')
            handoff = self.edge(edges, "requires", spec, "stages/01-script/output", nodes=nodes)
            self.assertEqual(nodes[handoff["to"]]["attributes"]["layer"], 4)
            self.edge(edges, "depends_on", spec, target="stage.pipeline-01-script")
            produced = self.edge(edges, "produces", spec, "stages/02-spec/output/[topic-slug]-spec.md", nodes=nodes)
            self.assertEqual(nodes[produced["to"]]["attributes"]["layer"], 4)
            self.assertFalse(any(n["attributes"].get("path", "").startswith("Topic") for n in nodes.values()))

    def test_missing_reference_is_unresolved_warning(self):
        temp, root = self.make_repo()
        with temp:
            report, nodes, _ = self.graph(root)
            self.assertEqual(report["status"], "WARN")
            open_items = [node for node in nodes.values() if node["type"] == "unresolved"]
            self.assertEqual([node["attributes"]["path"] for node in open_items], ["stages/02-spec/references/missing.md"])
            self.assertEqual(open_items[0]["status"], "open")

    def test_backward_reference_cycle_fails(self):
        temp, root = self.make_repo()
        with temp:
            (root / "stages/02-spec/references/missing.md").write_text("# now present\n", encoding="utf-8")
            text = SCRIPT_STAGE.replace("| Reference | `references/hook-system.md`", "| Later stage | `../02-spec/output/` | Full | Pattern 3 violation |\n| Reference | `references/hook-system.md`")
            (root / "stages/01-script/CONTEXT.md").write_text(text, encoding="utf-8")
            report, _, _ = self.graph(root)
            self.assertEqual(report["status"], "FAIL")

    def test_paths_outside_repository_are_rejected(self):
        temp, root = self.make_repo()
        with temp:
            text = SPEC_STAGE.replace("`../../shared/platform-specs.md`", "`../../../outside.md`")
            (root / "stages/02-spec/CONTEXT.md").write_text(text, encoding="utf-8")
            _, nodes, _ = self.graph(root)
            self.assertFalse(any("outside" in node["attributes"].get("path", "") for node in nodes.values() if node["type"] == "artifact"))
            self.assertTrue(any(node["type"] == "unresolved" and "outside" in node["title"] for node in nodes.values()))

    def test_fingerprint_tracks_stage_contracts_and_outputs(self):
        temp, root = self.make_repo()
        with temp:
            before, _ = audit_input_fingerprint(root)
            (root / "stages/02-spec/output/hello-spec.md").write_text("# spec\n", encoding="utf-8")
            after_output, _ = audit_input_fingerprint(root)
            self.assertNotEqual(before, after_output)
            (root / "stages/02-spec/CONTEXT.md").write_text(SPEC_STAGE + "\n", encoding="utf-8")
            self.assertNotEqual(after_output, audit_input_fingerprint(root)[0])

    def test_stage_context_manifest_routes_required_inputs(self):
        import icm_sync
        from icm_context import build_context_manifest, compact_context_manifest

        temp, root = self.make_repo()
        with temp:
            subprocess.run([*GIT, "init", "-q"], cwd=root, check=True)
            icm_sync.sync_graph(root)
            subprocess.run([*GIT, "add", "-A"], cwd=root, check=True)
            subprocess.run([*GIT, "commit", "-q", "-m", "init"], cwd=root, check=True)
            manifest = compact_context_manifest(build_context_manifest(root, subject="stage.pipeline-02-spec"))
            bootstrap = manifest["routes"]["bootstrap"]
            refs = {record["ref"] for by_status in bootstrap.get("artifact", {}).values() for record in by_status if isinstance(record, dict) and "ref" in record}
            self.assertIn("stages/02-spec/references/spec-format.md", refs)
            self.assertIn("shared/platform-specs.md", refs)
            self.assertIn("stages/02-spec/CONTEXT.md", {source["path"] for source in manifest["bootstrap_sources"]})


if __name__ == "__main__":
    unittest.main()
