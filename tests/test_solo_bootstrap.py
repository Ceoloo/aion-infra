"""Offline source and negative-control checks for the isolated Terraform candidate."""
import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "providers/gcp/terraform/environments/solo-synthetic-foundation/main.tf.json"
B = ROOT / "providers/gcp/terraform/environments/solo-synthetic-baseline/main.tf.json"
W = ROOT / "providers/gcp/terraform/modules/solo-synthetic-workloads/main.tf.json"
foundation, baseline, workload = [json.loads(p.read_text()) for p in (F, B, W)]
spec = importlib.util.spec_from_file_location("solo_guard", ROOT / "scripts/solo-bootstrap-guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

PROJECT = "aion-solo-test-fixture"
NUMBER = "12345678901"
PACKET = {"profile": guard.PROFILE, "region": guard.REGION, "project_id": PROJECT,
          "project_number": NUMBER, "cost_target_usd": "7.00", "hard_cap_claimed": False,
          "window_start": "2027-01-01T12:00:00Z", "window_end": "2027-01-01T13:30:00Z"}
SQL = {"address": "google_sql_database_instance.postgres", "mode": "managed",
       "change": {"actions": ["delete"], "before": {"project": PROJECT,
                  "name": "aion-solo-pg", "region": "us-central1"}, "after": None}}


class TestSoloBootstrap(unittest.TestCase):
    def test_exact_pinned_provider(self):
        for doc in (foundation, baseline, workload):
            self.assertEqual(doc["terraform"]["required_version"], "= 1.9.8")
            self.assertEqual(doc["terraform"]["required_providers"]["google"]["version"], ">= 5.30.0, < 7.0.0")
        for path in (F, B, W):
            self.assertIn('version     = "6.50.0"', path.with_name(".terraform.lock.hcl").read_text())

    def test_project_check(self):
        for doc in (foundation, baseline):
            self.assertTrue(doc["variable"]["project_id"]["sensitive"])
            self.assertIn("data.google_project.target.number", doc["resource"]["terraform_data"]["target_guard"]["lifecycle"]["precondition"]["condition"])
            self.assertEqual(doc["provider"]["google"]["region"], "us-central1")

    def test_budget_target(self):
        budget = foundation["resource"]["google_billing_budget"]["solo_target"]
        self.assertEqual(budget["amount"]["specified_amount"], {"currency_code": "USD", "units": "${var.budget_target_usd}"})
        self.assertEqual(budget["budget_filter"]["projects"], ["projects/${var.project_number}"])
        self.assertEqual(budget["budget_filter"]["credit_types_treatment"], "EXCLUDE_ALL_CREDITS")
        self.assertEqual([r["threshold_percent"] for r in budget["threshold_rules"]], [0.5, 0.8, 1.0])
        self.assertTrue(budget["all_updates_rule"]["disable_default_iam_recipients"])

    def test_private_buckets(self):
        for v in foundation["resource"]["google_storage_bucket"].values():
            self.assertEqual(v["public_access_prevention"], "enforced")
            self.assertTrue(v["uniform_bucket_level_access"])
            self.assertFalse(v["force_destroy"])
        self.assertEqual(baseline["terraform"]["backend"]["gcs"]["prefix"], "solo-synthetic-baseline")

    def test_only_read_only_wif(self):
        r = foundation["resource"]
        self.assertEqual(r["google_project_iam_custom_role"]["preflight_metadata"]["permissions"], ["run.services.get", "run.revisions.get"])
        self.assertEqual(r["google_project_iam_custom_role"]["review_object_get"]["permissions"], ["storage.objects.get"])
        condition = r["google_iam_workload_identity_pool_provider"]["preflight"]["attribute_condition"]
        for claim in ["repository_owner_id", "repository_id", "actor_id", "ref_protected", "workflow_ref", "workflow_dispatch", "solo-staging-synthetic"]:
            self.assertIn(claim, condition)
        self.assertNotIn("google_service_account_iam_member", baseline["resource"])

    def test_private_sql(self):
        settings = baseline["resource"]["google_sql_database_instance"]["postgres"]["settings"]
        self.assertEqual(settings["disk_size"], "${var.db_disk_gib}")
        self.assertFalse(settings["disk_autoresize"])
        self.assertEqual(settings["tier"], "${var.db_tier}")
        self.assertEqual(settings["availability_type"], "ZONAL")
        self.assertFalse(settings["ip_configuration"]["ipv4_enabled"])
        self.assertEqual(settings["ip_configuration"]["ssl_mode"], "ENCRYPTED_ONLY")
        self.assertNotIn("google_sql_user", baseline["resource"])

    def test_network_blocked_except_postgres(self):
        r = baseline["resource"]
        self.assertNotIn("google_compute_router_nat", r)
        self.assertFalse(r["google_compute_subnetwork"]["solo"]["private_ip_google_access"])
        firewall = r["google_compute_firewall"]
        self.assertEqual(firewall["allow_postgres"]["destination_ranges"], ["10.81.0.0/24"])
        self.assertEqual(firewall["allow_postgres"]["allow"]["ports"], ["5432"])
        self.assertEqual(firewall["deny_egress"]["destination_ranges"], ["0.0.0.0/0"])
        self.assertEqual(firewall["deny_ingress"]["source_ranges"], ["0.0.0.0/0"])

    def test_no_secret_values(self):
        r = baseline["resource"]
        self.assertNotIn("google_secret_manager_secret_version", r)
        for value in r["google_secret_manager_secret_iam_member"].values():
            self.assertEqual(value["role"], "roles/secretmanager.secretAccessor")
            self.assertTrue(value["member"].startswith("serviceAccount:${google_service_account."))

    def test_workload_deliberately_blocked(self):
        v = workload["variable"]["activation_mode"]
        self.assertEqual(v["default"], "review-only")
        self.assertIn('== "review-only"', v["validation"]["condition"])
        self.assertIn('== "approved-active"', workload["resource"]["terraform_data"]["no_activation"]["lifecycle"]["precondition"]["condition"])

    def test_internal_bounded_workloads(self):
        services = workload["resource"]["google_cloud_run_v2_service"]
        for service in services.values():
            self.assertEqual(service["ingress"], "INGRESS_TRAFFIC_INTERNAL_ONLY")
            self.assertEqual(service["scaling"], {"min_instance_count": 0})
            self.assertEqual(service["template"]["scaling"], {"min_instance_count": 0, "max_instance_count": 1})
            self.assertEqual(service["template"]["vpc_access"]["egress"], "ALL_TRAFFIC")
            self.assertFalse(service["template"]["containers"]["resources"]["startup_cpu_boost"])
        self.assertEqual(services["runtime"]["template"]["containers"]["resources"]["limits"]["memory"], "${var.runtime_memory}")
        self.assertEqual(services["keycloak"]["template"]["containers"]["resources"]["limits"]["memory"], "${var.keycloak_memory}")
        self.assertNotIn("allUsers", json.dumps(workload))
        self.assertNotIn("allAuthenticatedUsers", json.dumps(workload))

    def test_single_migration(self):
        job = workload["resource"]["google_cloud_run_v2_job"]["migrate"]["template"]
        self.assertEqual(job["task_count"], 1)
        self.assertEqual(job["parallelism"], 1)
        self.assertEqual(job["template"]["timeout"], "${var.migration_timeout_seconds}s")
        self.assertEqual(job["template"]["max_retries"], 0)
        self.assertEqual(job["template"]["containers"]["command"], ["node", "dist/migrate.js"])

    def test_no_activation_path(self):
        for doc in (foundation, baseline, workload):
            self.assertNotIn("google_project", doc.get("resource", {}))
            self.assertNotIn("local-exec", json.dumps(doc))
            self.assertNotIn("google_project_billing_info", doc.get("resource", {}))

    def test_cleanup_shape(self):
        self.assertEqual(guard.validate_destroy({"resource_changes":[SQL]}, PROJECT, NUMBER), [])

    def test_cleanup_rejects_other_project(self):
        plan = copy.deepcopy(SQL); plan["change"]["before"]["project"]="production"
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_creation(self):
        plan = copy.deepcopy(SQL); plan["change"]["actions"]=["create"]
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_wrong_name(self):
        plan = copy.deepcopy(SQL); plan["change"]["before"]["name"]="protected-db"
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_budget_removal(self):
        plan = copy.deepcopy(SQL); plan["address"]="google_billing_budget.solo_target"
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_noop(self):
        plan = copy.deepcopy(SQL); plan["change"]["actions"]=["no-op"]
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_unknown(self):
        plan = copy.deepcopy(SQL); plan["address"]="google_sql_database_instance.production"
        self.assertTrue(guard.validate_destroy({"resource_changes":[plan]}, PROJECT, NUMBER))

    def test_cleanup_rejects_repeated(self):
        self.assertTrue(guard.validate_destroy({"resource_changes":[SQL,SQL]}, PROJECT, NUMBER))

    def test_deadline(self):
        self.assertEqual(guard.deadline_state(PACKET, guard.strict_time("2027-01-01T12:30:00Z"), "7.00", 90, 30), "WINDOW_OPEN")
        self.assertEqual(guard.deadline_state(PACKET, guard.strict_time("2027-01-01T13:00:00Z"), "7.00", 90, 30), "CLEANUP_DUE")
        self.assertEqual(guard.deadline_state(PACKET, guard.strict_time("2027-01-01T13:30:00Z"), "7.00", 90, 30), "OVERDUE_CLEANUP_ESCALATE")

    def test_deadline_rejects_extension(self):
        p = dict(PACKET, window_end="2027-01-01T17:00:00Z")
        self.assertEqual(guard.deadline_state(p, guard.strict_time("2027-01-01T13:00:00Z"), "7.00", 90, 30), "BLOCK_INVALID_WINDOW")

    def test_deadline_rejects_guarantee_claim(self):
        p = dict(PACKET, hard_cap_claimed=True)
        self.assertEqual(guard.deadline_state(p, guard.strict_time("2027-01-01T13:00:00Z"), "7.00", 90, 30), "BLOCK_COST_SCOPE")


if __name__ == "__main__":
    unittest.main()
