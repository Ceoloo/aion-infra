#!/usr/bin/env python3
"""Static contracts for ephemeral Terraform credentials and write-only sinks."""
from pathlib import Path
import re
import unittest
ROOT = Path(__file__).resolve().parents[1] / 'providers/gcp/terraform'

def read(path): return (ROOT / path).read_text()
def block(text, name):
    match = re.search(r'variable "' + re.escape(name) + r'"\s*\{([^}]+)\}', text)
    if not match: raise AssertionError(name)
    return match.group(1)

class SecretStateContract(unittest.TestCase):
    def test_root_toolchain(self):
        for env in ('production', 'staging'):
            self.assertIn('required_version = "= 1.11.4"', read(f'environments/{env}/versions.tf'))
    def test_root_credentials_ephemeral(self):
        for env in ('production', 'staging'):
            for name in ('app_password', 'migrator_password'):
                b = block(read(f'environments/{env}/variables.tf'), name)
                self.assertRegex(b, r'ephemeral\s*=\s*true')
                self.assertRegex(b, r'sensitive\s*=\s*true')
    def test_module_credentials_ephemeral(self):
        for mod, names in {'database': ('app_password', 'migrator_password'), 'secrets': ('database_url', 'migration_database_url')}.items():
            for name in names:
                b = block(read(f'modules/{mod}/variables.tf'), name)
                self.assertRegex(b, r'ephemeral\s*=\s*true')
                self.assertRegex(b, r'sensitive\s*=\s*true')
    def test_database_write_only(self):
        s = read('modules/database/main.tf')
        self.assertEqual(s.count('password_wo         ='), 2)
        self.assertEqual(s.count('password_wo_version ='), 2)
        self.assertNotRegex(s, r'(?m)^\s*password\s*=')
    def test_secret_write_only(self):
        s = read('modules/secrets/main.tf')
        self.assertEqual(s.count('secret_data_wo         ='), 2)
        self.assertEqual(s.count('secret_data_wo_version ='), 2)
        self.assertNotRegex(s, r'(?m)^\s*secret_data\s*=')
    def test_rotation_counter(self):
        for env in ('production', 'staging'):
            s = read(f'environments/{env}/main.tf')
            self.assertEqual(len(re.findall(r'credential_version\s*=\s*var\.credential_version', s)), 2)
            b = block(read(f'environments/{env}/variables.tf'), 'credential_version')
            self.assertIn('default', b)
            self.assertIn('floor', b)
        for mod in ('database','secrets'):
            self.assertIn('floor', block(read(f'modules/{mod}/variables.tf'), 'credential_version'))
    def test_no_secret_data_sources_or_outputs(self):
        for path in ROOT.rglob('*.tf'):
            s = path.read_text()
            self.assertNotRegex(s, r'data\s+"google_secret_manager_secret_version')
        for path in ROOT.rglob('outputs.tf'):
            self.assertNotRegex(path.read_text(), r'var\.(app_password|migrator_password|database_url|migration_database_url)')
    def test_role_separation_preserved(self):
        s = read('modules/secrets/main.tf')
        self.assertIn('var.runtime_service_account_email', s)
        self.assertIn('var.migration_service_account_email', s)
        self.assertIn('runtime_reads_database_url', s)
        self.assertIn('migrator_reads_migration_url', s)
    def test_root_urls_only_write_only_module(self):
        for env in ('production','staging'):
            s = read(f'environments/{env}/main.tf')
            self.assertEqual(s.count('var.app_password'), 2)
            self.assertEqual(s.count('var.migrator_password'), 2)
            self.assertNotRegex(s, r'(?m)^\s*output\s+.*password')

if __name__ == '__main__': unittest.main()
