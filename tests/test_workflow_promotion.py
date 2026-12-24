from __future__ import annotations
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from workflow_promote_check import validate_promotion
VALID='''# Promotion Record\n\ndate: 2026-09-24\nstatus: promoted\nsource_repository: example-org/source-repo\ndestination_repository: element-bendr/example\nsource_record: records/example.md\ndestination_record: docs/origin.md\npromotion_commit: unknown\n\n## Authority change\n\nFrom this promotion onward, the destination repository is authoritative for the promoted material.\nThis record remains only as a historical pointer.\n'''
class PromotionTests(unittest.TestCase):
    def setup_repo(self):
        t=tempfile.TemporaryDirectory(); r=Path(t.name); (r/"records").mkdir(parents=True); (r/"promoted").mkdir(); (r/"records/example.md").write_text("# source\n"); return t,r
    def write(self,r,c): p=r/"promoted/example.md"; p.write_text(c); return p
    def test_valid_record_passes_local_validation(self):
        t,r=self.setup_repo(); self.assertEqual(validate_promotion(r,self.write(r,VALID)),[]); t.cleanup()
    def test_missing_destination_fails(self):
        t,r=self.setup_repo(); errors=validate_promotion(r,self.write(r,VALID.replace("destination_repository: element-bendr/example\n",""))); self.assertIn("missing field: destination_repository",errors); t.cleanup()
    def test_missing_local_source_fails(self):
        t,r=self.setup_repo(); errors=validate_promotion(r,self.write(r,VALID.replace("records/example.md","records/missing.md"))); self.assertTrue(any("does not exist" in e for e in errors)); t.cleanup()
    def test_missing_authority_transfer_fails(self):
        t,r=self.setup_repo(); errors=validate_promotion(r,self.write(r,VALID.replace("the destination repository is authoritative","the destination repository has a copy"))); self.assertTrue(any("authority" in e for e in errors)); t.cleanup()
    def test_placeholder_fails(self):
        t,r=self.setup_repo(); errors=validate_promotion(r,self.write(r,VALID.replace("element-bendr/example","<owner/repo>"))); self.assertIn("unresolved placeholder: destination_repository",errors); t.cleanup()
if __name__=="__main__":unittest.main()
