from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bootstrap_check.py"

def load_module():
    spec = importlib.util.spec_from_file_location("bootstrap_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module

def valid_context(m):
    return "\n".join(["Project: Demo", "Repository: example/demo", "Purpose: Production demo", "Repository class: production-system", "Risk tier: high", "Runtime/dependency role: both", "CI policy: required", "## Protected state"])

def valid_handoff(m):
    return "\n".join(["## Execution mode", "", "implementation", *m.REQUIRED_HANDOFF_LABELS[1:-1], "- template source: 2.1.0"])

class BootstrapContractTests(unittest.TestCase):
    def test_contract_covers_handoff_resume_state(self):
        m=load_module(); self.assertIn("## Execution mode",m.REQUIRED_HANDOFF_LABELS); self.assertIn("## Minimum resume context",m.REQUIRED_HANDOFF_LABELS); self.assertIn("Runtime/dependency role:",m.REQUIRED_CONTEXT_LABELS)
    def test_placeholder_detection_is_generic(self):
        m=load_module(); self.assertEqual(m.find_placeholders("A <x> B <y>"),["<x>","<y>"])
    def test_inline_code_placeholder_examples_are_not_flagged(self):
        m = load_module()
        context = valid_context(m) + "\n1. replace all `<replace-with-...>` and `<define>` placeholders;"
        self.assertEqual(m.validate_texts(context, valid_handoff(m)), [])
        errors = m.validate_texts(valid_context(m) + "\n- <define>", valid_handoff(m))
        self.assertTrue(any("<define>" in error for error in errors), errors)
    def test_child_graph_must_be_initialized(self):
        import tempfile
        m = load_module()
        with tempfile.TemporaryDirectory() as directory:
            errors = m.validate_icm_graph(Path(directory))
        self.assertTrue(errors)
        self.assertTrue(any("scripts/icm_sync.py" in error for error in errors), errors)
    def test_valid_enums_pass(self):
        m=load_module(); self.assertEqual(m.validate_texts(valid_context(m),valid_handoff(m)),[])
    def test_invalid_context_enum_fails(self):
        m=load_module(); errors=m.validate_texts(valid_context(m).replace("Risk tier: high","Risk tier: banana"),valid_handoff(m)); self.assertTrue(any("Risk tier" in e for e in errors))
    def test_invalid_execution_mode_fails(self):
        m=load_module(); errors=m.validate_texts(valid_context(m),valid_handoff(m).replace("implementation","reckless")); self.assertTrue(any("Execution mode" in e for e in errors))
    def test_missing_identity_fails_closed(self):
        m = load_module()
        errors = m.validate_texts(valid_context(m).replace("Repository: example/demo", "Repository:"), valid_handoff(m))
        self.assertTrue(any("Repository:" in error for error in errors), errors)

    def test_invalid_repository_identity_fails_closed(self):
        m = load_module()
        errors = m.validate_texts(valid_context(m).replace("Repository: example/demo", "Repository: not-a-repository"), valid_handoff(m))
        self.assertTrue(any("expected owner/repository" in error for error in errors), errors)

    def test_missing_template_provenance_fails_closed(self):
        m = load_module()
        errors = m.validate_texts(valid_context(m), valid_handoff(m).replace("- template source: 2.1.0", "- template source:"))
        self.assertTrue(any("template source must be recorded" in error for error in errors), errors)

    def test_required_ci_needs_installed_workflow(self):
        import tempfile
        m = load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertTrue(m.validate_ci_policy(root, valid_context(m)))
            workflows = root / ".github" / "workflows"
            workflows.mkdir(parents=True)
            (workflows / "template-self-test.yml").write_text("name: inert\n", encoding="utf-8")
            self.assertTrue(m.validate_ci_policy(root, valid_context(m)))
            (workflows / "ci.yml").write_text("name: CI\n", encoding="utf-8")
            self.assertEqual(m.validate_ci_policy(root, valid_context(m)), [])

    def test_new_project_readme_cannot_be_canonical_template(self):
        import tempfile
        m = load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertTrue(m.validate_project_readme(root))
            (root / "README.md").write_text("# ICM Repo Template\n", encoding="utf-8")
            self.assertTrue(m.validate_project_readme(root))
            (root / "README.md").write_text("# Fresh Child\n", encoding="utf-8")
            self.assertEqual(m.validate_project_readme(root), [])

    def test_template_mode_allows_placeholders_but_requires_structure(self):
        m=load_module(); context="\n".join(["Project: <x>", "Repository: <x>", "Purpose: <x>", "Repository class: <x>","Risk tier: <x>","Runtime/dependency role: <x>","CI policy: <x>","Protected state"]); handoff="\n".join(m.REQUIRED_HANDOFF_LABELS)+"\n<x>"; self.assertEqual(m.validate_texts(context,handoff,allow_placeholders=True),[])
if __name__=="__main__": unittest.main()
