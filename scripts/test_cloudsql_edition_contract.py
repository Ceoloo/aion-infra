"""Offline source-contract regressions; not Cloud SQL API certification."""
from pathlib import Path
import unittest
R = Path(__file__).resolve().parents[1] / "providers/gcp/terraform"
P = R / "environments/production"
M = R / "modules/database"
class EditionContract(unittest.TestCase):
    def test_production_explicit_enterprise(self):
        s=(P/"variables.tf").read_text(); b=s.split('variable "database_edition"',1)[1].split('variable "database_availability_type"',1)[0]
        self.assertIn('default     = "ENTERPRISE"', b); self.assertIn('nullable    = false', b); self.assertNotIn('== null', b)
    def test_example_and_wiring(self):
        self.assertIn('database_edition = "ENTERPRISE"',(P/"terraform.tfvars.example").read_text()); self.assertIn('edition                        = var.database_edition',(P/"main.tf").read_text())
    def test_module_fail_closed_for_known_tiers(self):
        s=(M/"main.tf").read_text(); self.assertIn('precondition {',s); self.assertIn('var.edition == "ENTERPRISE"',s)
        for tier in ['custom-', 'f1-micro', 'g1-small', 'n1-', 'n2-', 'n2d-']: self.assertIn(tier,s)
    def test_staging_null_compatibility_preserved(self):
        s=(M/"variables.tf").read_text().split('variable "edition"',1)[1]; self.assertIn('default     = null',s); self.assertIn('var.edition == null ||', (M/"main.tf").read_text())
    def test_production_safety_unchanged(self):
        s=(P/"main.tf").read_text(); m=(M/"main.tf").read_text(); self.assertIn('deletion_protection            = true',s); self.assertIn('ipv4_enabled                                  = false',m); self.assertIn('ssl_mode                                      = "ENCRYPTED_ONLY"',m)
    def test_known_tier_policy_examples(self):
        import json, os, re, subprocess
        source=(M/"main.tf").read_text()
        condition=re.search(r'condition\s*=\s*(var\.edition == null \|\| !can\(regex\(.+)',source).group(1)
        binary=os.environ.get("AION_TERRAFORM_BIN", "terraform")
        cwd=os.environ["AION_TERRAFORM_CONSOLE_DIR"]
        cases=[("db-custom-2-7680","ENTERPRISE",True),("db-custom-1-3840","ENTERPRISE",True),("db-g1-small","ENTERPRISE",True),("db-f1-micro","ENTERPRISE",True),("db-custom-2-7680","ENTERPRISE_PLUS",False),("db-g1-small","ENTERPRISE_PLUS",False),("db-custom-2-7680",None,True)]
        for tier,edition,expected in cases:
            expr=condition.replace("var.edition",json.dumps(edition)).replace("var.tier",json.dumps(tier))
            result=subprocess.run([binary,"console"],input=expr+"\n",text=True,capture_output=True,cwd=cwd,check=True)
            self.assertEqual(result.stdout.strip(),str(expected).lower(),(tier,edition,result.stdout,result.stderr))
if __name__ == '__main__': unittest.main()
