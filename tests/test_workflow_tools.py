from __future__ import annotations
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from workflow_lib import git_blob,safe_repo_path,stage_staleness,state_files,validate_state
class WorkflowToolsTests(unittest.TestCase):
    def make_repo(self):
        t=tempfile.TemporaryDirectory(); r=Path(t.name); subprocess.run(["git","init","-q",str(r)],check=True); (r/"workflow/active/demo").mkdir(parents=True); (r/"dep.txt").write_text("one\n"); (r/"workflow/active/demo/CONTEXT.md").write_text("# demo\n"); return t,r
    def test_safe_path_rejects_escape(self):
        with tempfile.TemporaryDirectory() as v:
            self.assertRaises(ValueError,safe_repo_path,Path(v),"../escape")
    def test_state_discovery_rejects_symlink_escape(self):
        t,r=self.make_repo()
        outside=tempfile.TemporaryDirectory()
        try:
            p=Path(outside.name)/"state.json"
            p.write_text(json.dumps({"schema_version":1,"workflow_id":"demo","status":"active"}))
            target=r/"workflow/active/demo/state.json"
            try:
                target.symlink_to(p)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            with self.assertRaisesRegex(ValueError,"escapes repository root"):
                state_files(r)
        finally:
            outside.cleanup(); t.cleanup()
    def test_changed_dependency_propagates_downstream(self):
        t,r=self.make_repo(); current=git_blob(r,"dep.txt"); state={"schema_version":1,"workflow_id":"demo","title":"demo","status":"active","active_stage":"02-use","stages":[{"id":"01-source","status":"certified","context":"workflow/active/demo/CONTEXT.md","depends_on_stages":[],"depends_on":[{"path":"dep.txt","blob":current}],"outputs":[]},{"id":"02-use","status":"active","context":"workflow/active/demo/CONTEXT.md","depends_on_stages":["01-source"],"depends_on":[],"outputs":[]}]}; self.assertFalse(stage_staleness(r,state)["01-source"]["stale"]); (r/"dep.txt").write_text("two\n"); after=stage_staleness(r,state); self.assertTrue(after["01-source"]["stale"]); self.assertTrue(after["02-use"]["stale"]); t.cleanup()
    def test_state_validation_accepts_minimal_active_workflow(self):
        t,r=self.make_repo(); context = "# Demo\n\n## Authority / ownership\nrepo\n## Inputs\nnone\n## Objective\ntest\n## In Scope\ntest\n## Out of Scope\nnone\n## Dependencies\nnone\n## Process\ntest\n## Outputs\nnone\n## Acceptance\npass\n## Verify\ntest\n## Protected State\nnone\n## Known closed decisions\nnone\n## Stop Conditions\nnone\n"; (r/"workflow/active/demo/CONTEXT.md").write_text(context); state={"schema_version":1,"workflow_id":"demo","title":"demo","status":"active","active_stage":"01-demo","provenance":{"started_from_commit":None,"validated_commit":None},"execution":{"mode":"implementation","branch":"main","worktree":str(r),"owner":"coordinator","write_paths":["*"]},"stages":[{"id":"01-demo","status":"active","context":"workflow/active/demo/CONTEXT.md","depends_on_stages":[],"depends_on":[{"path":"dep.txt","blob":None}],"outputs":[],"completion_report":None}]}; p=r/"workflow/active/demo/state.json"; p.write_text(json.dumps(state)); self.assertEqual(validate_state(r,p),[]); t.cleanup()
if __name__=="__main__": unittest.main()
