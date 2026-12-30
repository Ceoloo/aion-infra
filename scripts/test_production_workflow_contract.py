import pathlib,re,unittest
root=pathlib.Path(__file__).resolve().parents[1]
class Contract(unittest.TestCase):
 def setUp(self):
  self.w=(root/'.github/workflows/production-infrastructure-plan.yml').read_text()
  self.legacy=(root/'.github/workflows/deploy-gcp.yml').read_text()
  self.action=(root/'.github/actions/gcp-deploy/action.yml').read_text()
 def test_manual_only(self):
  self.assertIn('workflow_dispatch:',self.w); self.assertNotIn('  push:',self.w)
 def test_immutable_image(self):
  pattern=r'^ghcr\.io/ceoloo/aion-runtime@sha256:[0-9a-f]{64}$'
  self.assertTrue(re.fullmatch(pattern,'ghcr.io/ceoloo/aion-runtime@sha256:'+'a'*64))
  for x in ['ghcr.io/ceoloo/aion-runtime:latest','ghcr.io/ceoloo/aion-runtime:'+'a'*40,'evil@sha256:'+'a'*64]:
   self.assertFalse(re.fullmatch(pattern,x))
  self.assertIn('ghcr\\.io/ceoloo/aion-runtime@sha256:',self.w)
 def test_source_separate(self):
  self.assertIn('RUNTIME_SHA: ${{ inputs.runtime_git_sha }}',self.w)
  self.assertIn('^[0-9a-f]{40}$',self.w)
 def test_required_metadata(self):
  for x in ['PRODUCTION_GATEWAY_API_KEYS_SECRET_ID','PRODUCTION_GATEWAY_API_KEYS_SECRET_VERSION','PRODUCTION_CREDENTIAL_VERSION','PRODUCTION_RUNTIME_INVOKER_MEMBERS','PRODUCTION_NOTIFICATION_EMAIL']:
   self.assertIn(x,self.w)
 def test_no_cloud_or_state(self):
  for x in ['terraform plan','terraform apply','google-github-actions/auth','gcloud ','-backend-config']:
   self.assertNotIn(x,self.w)
  self.assertIn('init -backend=false',self.w)
 def test_legacy_production_removed(self):
  self.assertNotIn('  production:',self.legacy)
  self.assertIn("if: inputs.environment == 'production'",self.action)
  self.assertLess(self.action.index('refuse legacy production execution'),self.action.index('Resolve names'))
 def test_no_secret_payload(self):
  self.assertNotIn('secrets.',self.w)
 def test_exact_target(self):
  self.assertIn('aion-foundation-core',self.w)
  self.assertIn('aion-core-154213589008-production-tfstate',self.w)
if __name__=='__main__': unittest.main()
