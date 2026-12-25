"""Offline negative/positive staging guard fixtures; no GCP/Terraform or credentials."""
import copy
import datetime
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).with_name("reviewed-staging-release.py")
spec = importlib.util.spec_from_file_location("stage", path)
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
A = "ghcr.io/ceoloo/aion-runtime@sha256:" + "a" * 64
B = "ghcr.io/ceoloo/aion-runtime@sha256:" + "b" * 64
ENV = {
    "GITHUB_EVENT_NAME":"workflow_dispatch", "GITHUB_REF":"refs/heads/main",
    "STAGE_ENABLED":"true", "STAGE_CANDIDATE_IMAGE":A, "STAGE_PRIOR_IMAGE":B,
    "STAGE_CANDIDATE_SHA":"c"*40, "STAGE_PRIOR_SHA":"d"*40, "GITHUB_SHA":"e"*40,
    "STAGE_PLAN_SHA":"f"*64, "STAGE_PACKET_SHA":"1"*64, "STAGE_CHANGE":"AIO-121",
    "STAGE_PROJECT":"synthetic-staging", "STAGE_PRODUCTION_PROJECT":"synthetic-production",
    "REGION":"us-central1", "TF_VERSION":"1.9.8",
    "STAGE_STATE_BUCKET":"synthetic-state", "STAGE_REVIEW_BUCKET":"synthetic-review",
    "STAGE_WIF":"fixture-only", "STAGE_SERVICE_ACCOUNT":"release@synthetic-staging.iam.gserviceaccount.com"
}
now = datetime.datetime.now(datetime.timezone.utc)
utc = lambda dt: dt.isoformat(timespec="seconds").replace("+00:00","Z")
PACK = {
    "environment":"staging", "production_authorized":False,
    "infra_commit":ENV["GITHUB_SHA"], "project":ENV["STAGE_PROJECT"], "region":ENV["REGION"],
    "change_ticket":ENV["STAGE_CHANGE"], "plan_sha256":ENV["STAGE_PLAN_SHA"],
    "candidate_image":A, "candidate_git_sha":ENV["STAGE_CANDIDATE_SHA"],
    "prior_image":B,"prior_git_sha":ENV["STAGE_PRIOR_SHA"],
    "rollback_qualification":"exact-image-pair-passed", "decision":"approved-isolated-staging-test-only",
    "reviewers":{"operator":"operator fixture","maintainer":"maintainer fixture","independent_security":"independent fixture"},
    "rollback_evidence_ref":"fixture","artifact_provenance_ref":"fixture","signed_approval_ref":"fixture",
    "restore_evidence_ref":"fixture","security_review_ref":"fixture","maintainer_review_ref":"fixture",
    "operator_review_ref":"fixture", "candidate_build_time":"2026-12-24T00:00:00Z",
    "cost_ceiling_usd":1, "approved_window_utc":{"start":utc(now-datetime.timedelta(hours=1)),"end":utc(now+datetime.timedelta(hours=1))}
}
PLAN = {
    "terraform_version":"1.9.8", "complete":True,
    "variables":{k:{"value":v} for k,v in {
        "project_id":ENV["STAGE_PROJECT"],"region":ENV["REGION"],"image":B,"git_sha":ENV["STAGE_PRIOR_SHA"]}.items()},
    "resource_changes":[{"address":addr,"mode":"managed","change":{"actions":["no-op"]}} for addr in
        ["module.runtime.google_cloud_run_v2_service.runtime","module.runtime.google_cloud_run_v2_job.migrate"]]
}
REV = "aion-staging-runtime-00001-abc"
SVC = {"status":{"latestReadyRevisionName":REV,"latestCreatedRevisionName":REV,"traffic":[{"revisionName":REV,"percent":100}]}}
REVISION = {"metadata":{"name":REV},"status":{"imageDigest":A,"conditions":[{"type":"Ready","status":"True"}]} ,
            "spec":{"containers":[{"env":[{"name":"GIT_SHA","value":ENV["STAGE_CANDIDATE_SHA"]}]}]}}


class StagingReleaseChecks(unittest.TestCase):
    def test_valid_dispatch(self):
        stage.request(ENV)

    def test_no_push_nonmain_or_disabled(self):
        for values in ({"GITHUB_EVENT_NAME":"push"},{"GITHUB_REF":"refs/heads/test"},{"STAGE_ENABLED":""}):
            with self.subTest(values=values), self.assertRaises(stage.GuardError):
                stage.request({**ENV, **values})

    def test_reject_tag_or_bad_commit(self):
        for values in ({"STAGE_CANDIDATE_IMAGE":"ghcr.io/ceoloo/aion-runtime:latest"},
                       {"STAGE_CANDIDATE_IMAGE":B},{"STAGE_CANDIDATE_SHA":"abc"},
                       {"STAGE_CANDIDATE_SHA":ENV["STAGE_PRIOR_SHA"]}):
            with self.subTest(values=values), self.assertRaises(stage.GuardError):
                stage.request({**ENV, **values})

    def test_missing_window_input_hash_and_separate_target(self):
        for values in ({"STAGE_PLAN_SHA":""},{"STAGE_PACKET_SHA":""},{"STAGE_CHANGE":""},
                       {"STAGE_PROJECT":ENV["STAGE_PRODUCTION_PROJECT"]},
                       {"STAGE_REVIEW_BUCKET":ENV["STAGE_STATE_BUCKET"]},
                       {"STAGE_SERVICE_ACCOUNT":"release@synthetic-production.iam.gserviceaccount.com"},
                       {"STAGE_WIF":""}):
            with self.subTest(values=values), self.assertRaises(stage.GuardError):
                stage.request({**ENV, **values})

    def test_packet_binds_exact_target_pair_and_approval(self):
        self.assertEqual(stage.packet(PACK, ENV), PACK["candidate_build_time"])
        for values in ({"project":"synthetic-other"},{"region":"us-east1"},{"infra_commit":"0"*40},
                       {"production_authorized":True},{"candidate_image":B},{"plan_sha256":"1"*64},
                       {"prior_git_sha":"5"*40},{"rollback_qualification":"unverified"},
                       {"decision":"draft"},{"operator_review_ref":""},{"cost_ceiling_usd":0},
                       {"approved_window_utc":{"start":"2026-01-01T00:00:00Z","end":"2026-01-02T00:00:00Z"}},
                       {"reviewers":{"operator":"same","maintainer":"other","independent_security":"same"}}):
            with self.subTest(values=values), self.assertRaises(stage.GuardError):
                stage.packet({**PACK, **values}, ENV)

    def test_plan_must_preserve_current_release_config(self):
        stage.plan(PLAN, ENV)
        for key, value in [("project_id","synthetic-prod"),("image",A),("git_sha",ENV["STAGE_CANDIDATE_SHA"])]:
            obj = copy.deepcopy(PLAN)
            obj["variables"][key]["value"] = value
            with self.subTest(key=key), self.assertRaises(stage.GuardError):
                stage.plan(obj, ENV)

    def test_plan_rejects_create_update_replacement_delete_drift(self):
        for actions in (["create"],["update"],["delete"],["delete","create"]):
            obj = copy.deepcopy(PLAN)
            obj["resource_changes"][0]["change"]["actions"] = actions
            with self.subTest(actions=actions), self.assertRaises(stage.GuardError):
                stage.plan(obj, ENV)
        obj = copy.deepcopy(PLAN)
        obj["resource_drift"] = [{"mode":"managed","change":{"actions":["update"]}}]
        with self.assertRaises(stage.GuardError):
            stage.plan(obj, ENV)

    def test_plan_rejects_missing_existing_runtime_or_incomplete(self):
        for values in ({"resource_changes":[]},{"resource_changes":PLAN["resource_changes"][:1]},
                       {"complete":False},{"deferred_changes":[{}]},{"terraform_version":"1.0.0"}):
            with self.subTest(values=values), self.assertRaises(stage.GuardError):
                stage.plan({**PLAN, **values}, ENV)

    def test_actual_service_traffic_not_just_declared_sha(self):
        self.assertEqual(stage.service(SVC), REV)
        for change in ({"traffic":[{"revisionName":REV,"percent":80},{"revisionName":"other","percent":20}]},
                       {"latestCreatedRevisionName":"other"},{"traffic":[]}):
            with self.subTest(change=change), self.assertRaises(stage.GuardError):
                stage.service({"status":{**SVC["status"],**change}})

    def test_actual_resolved_digest_and_commit_are_separate(self):
        stage.revision(REVISION, A, ENV["STAGE_CANDIDATE_SHA"], REV)
        for status in ({"imageDigest":B},{"imageDigest":""},{"conditions":[]}):
            with self.subTest(status=status), self.assertRaises(stage.GuardError):
                stage.revision({**REVISION,"status":{**REVISION["status"],**status}}, A, ENV["STAGE_CANDIDATE_SHA"], REV)
        with self.assertRaises(stage.GuardError):
            stage.revision(REVISION, A, ENV["STAGE_PRIOR_SHA"], REV)


if __name__ == "__main__":
    unittest.main(verbosity=2)
