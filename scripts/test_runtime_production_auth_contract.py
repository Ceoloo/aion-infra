"""Offline source-contract checks; does not replace Terraform provider validation."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'providers/gcp/terraform'
MOD = ROOT / 'modules/runtime'
PROD = ROOT / 'environments/production'
ENV = {
    'AION_AUTH_MODE': 'auth_mode',
    'AION_AUTH_PROVIDER': 'auth_provider',
    'CRM_PROVIDER': 'crm_provider',
    'DATABASE_SSL': 'database_ssl',
    'DATABASE_SSL_REJECT_UNAUTHORIZED': 'database_ssl_reject_unauthorized',
}
VARS = list(ENV.values()) + ['gateway_api_keys_secret_id', 'gateway_api_keys_secret_version']

class Contract(unittest.TestCase):
    def test_variables_defined_in_module_and_production(self):
        for path in [MOD / 'variables.tf', PROD / 'variables.tf']:
            source = path.read_text()
            for var in VARS:
                self.assertEqual(source.count(f'variable "{var}"'), 1)
    def test_production_wiring(self):
        source = (PROD / 'main.tf').read_text()
        for var in VARS:
            self.assertRegex(source, rf'(?m)^\s+{var}\s*=\s*var\.{var}\s*$')
    def test_env_mapping(self):
        source = (MOD / 'main.tf').read_text()
        service, job = source.split('# ── One-shot migration job')
        for env, var in ENV.items():
            self.assertRegex(service, rf'{env}\s*=\s*(?:var\.{var}|var\.{var} == null \? null : tostring\(var\.{var}\))')
        self.assertIn('name = "AION_GATEWAY_API_KEYS"', service)
        self.assertIn('secret  = var.gateway_api_keys_secret_id', service)
        self.assertIn('version = var.gateway_api_keys_secret_version', service)
        self.assertNotIn('AION_GATEWAY_API_KEYS', job)
    def test_fail_closed_validations(self):
        for path in [MOD / 'variables.tf', PROD / 'variables.tf']:
            source = path.read_text()
            for expected in ['var.auth_mode == "required"', 'var.auth_provider == "api-key"', 'var.database_ssl_reject_unauthorized', 'var.database_ssl', '[1-9][0-9]*']:
                self.assertIn(expected, source)
    def test_no_secret_payload_input(self):
        for path in [MOD / 'variables.tf', PROD / 'variables.tf']:
            self.assertNotRegex(path.read_text(), r'variable "gateway_api_keys"')
        self.assertNotIn('secret_data', (MOD / 'main.tf').read_text())
    def test_example_has_no_secret_payload(self):
        source = (PROD / 'terraform.tfvars.example').read_text()
        self.assertNotRegex(source, r'(?m)^\s*gateway_api_keys_secret_id\s*=')
        self.assertNotRegex(source, r'(?m)^\s*gateway_api_keys_secret_version\s*=')
        self.assertIn('auth_mode', source)
    def test_no_public_policy_change(self):
        source = (PROD / 'main.tf').read_text()
        self.assertIn('allow_unauthenticated = false', source)
    def test_no_migration_credential_in_service(self):
        source = (MOD / 'main.tf').read_text().split('# ── One-shot migration job')[0]
        self.assertNotIn('name = "MIGRATION_DATABASE_URL"', source)

if __name__ == '__main__':
    unittest.main()
