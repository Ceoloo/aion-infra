"""Offline fixtures for founder-governed, synthetic-only preflight."""
import copy
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).with_name("solo-staging-qualification.py")
spec = importlib.util.spec_from_file_location("solo", path)
solo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solo)

NOW = datetime.datetime.now(datetime.timezone.utc)
def stamp(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")

A = "ghcr.io/ceoloo/aion-runtime@sha256:" + "a"*64
B = "ghcr.io/ceoloo/aion-runtime@sha256:" + "b"*64
WIF = "projects/123456/locations/global/workloadIdentityPools/solo-pool/providers/solo-provider"
EXCLUDED = {
    "protected_staging":{"project":"protected-fixture","state_bucket":"protected-state",
                         "review_bucket":"protected-review","wif_provider":"projects/123456/locations/global/workloadIdentityPools/staging-pool/providers/staging-provider"},
    "production":{"project":"NONE_CONFIRMED","state_bucket":"NONE_CONFIRMED","review_bucket":"NONE_CONFIRMED","wif_provider":"NONE_CONFIRMED"},
}
ENV = {
    "GITHUB_EVENT_NAME":"workflow_dispatch", "GITHUB_REF":"refs/heads/main",
    "GITHUB_REPOSITORY":"Ceoloo/aion-infra", "GITHUB_REPOSITORY_OWNER_ID":"42",
    "GITHUB_ACTOR_ID":"42", "GITHUB_ACTOR":"founder-fixture", "SOLO_TRIGGERING_ACTOR":"founder-fixture",
    "GITHUB_RUN_ID":"10001","GITHUB_RUN_ATTEMPT":"1","SOLO_REF_PROTECTED":"true",
    "SOLO_FOUNDER_ID":"42","SOLO_FOUNDER_LOGIN":"founder-fixture","SOLO_ENVIRONMENT_ID":"73",
    "SOLO_POLICY_DOCS_COMMIT":"9"*40,"SOLO_INFRA_TREE_SHA":"a"*40,"STAGE_ENABLED":"true",
    "STAGE_CANDIDATE_IMAGE":A,"STAGE_PRIOR_IMAGE":B,
    "STAGE_CANDIDATE_SHA":"c"*40,"STAGE_PRIOR_SHA":"d"*40,"GITHUB_SHA":"e"*40,
    "STAGE_PLAN_SHA":"f"*64,"STAGE_PACKET_SHA":"1"*64,"STAGE_CHANGE":"AIO-140",
    "STAGE_PROJECT":"solo-fixture","STAGE_STATE_BUCKET":"solo-state-fixture","STAGE_REVIEW_BUCKET":"solo-review-fixture",
    "STAGE_WIF":WIF,"STAGE_SERVICE_ACCOUNT":"aion-solo-preflight@solo-fixture.iam.gserviceaccount.com",
    "REGION":"us-central1","TF_VERSION":"1.9.8","SOLO_EXCLUDED_TARGETS_JSON":json.dumps(EXCLUDED),
    "SOLO_WINDOW_START_UTC":stamp(NOW-datetime.timedelta(hours=1)),
    "SOLO_WINDOW_END_UTC":stamp(NOW+datetime.timedelta(hours=1)),"SOLO_COST_CAP_USD":"1.50"
}
HISTORY = [{
    "state":"approved", "comment":solo.approval_comment(ENV),
    "user":{"id":42,"login":"founder-fixture","type":"User"},
    "environments":[{"name":solo.ENVIRONMENT,"id":73}]
}]
MANIFEST = {
    "infra_commit":ENV["GITHUB_SHA"],"infra_tree":ENV["SOLO_INFRA_TREE_SHA"],"runtime_commit":ENV["STAGE_CANDIDATE_SHA"],
    "policy_docs_commit":ENV["SOLO_POLICY_DOCS_COMMIT"],"candidate_image":A,"prior_image":B,
    "prior_runtime_commit":ENV["STAGE_PRIOR_SHA"],"plan_sha256":ENV["STAGE_PLAN_SHA"],
    "core_commit":"2"*40,"data_commit":"3"*40,"sentinel_commit":"4"*40,
    "core_tree":"5"*40,"data_tree":"6"*40,"sentinel_tree":"7"*40,"runtime_tree":"8"*40,"policy_docs_tree":"9"*40,
}
PACKET = {
    "profile":solo.PROFILE,"environment":solo.ENVIRONMENT,"qualification_only":True,
    "deployment_authorized":False,"production_authorized":False,
    "change_ticket":ENV["STAGE_CHANGE"],"project":ENV["STAGE_PROJECT"],"region":ENV["REGION"],
    "founder_github_id":"42","founder_github_login":"founder-fixture",
    "decision":"approved-read-only-synthetic-qualification",
    "excluded_targets_sha256":solo.digest(ENV["SOLO_EXCLUDED_TARGETS_JSON"]),
    "rollback_qualification":"exact-image-pair-passed","manifest":MANIFEST,
    "approved_window_utc":{"start":ENV["SOLO_WINDOW_START_UTC"],"end":ENV["SOLO_WINDOW_END_UTC"]},
    "cost_ceiling_usd":1.5,"isolation":{key:True for key in solo.ISOLATION},
    "requested_actions":["read-private-qualification-records","verify-pinned-source-trees","parse-saved-plan-locally","read-prior-revision-metadata"],
    "implementation_run_id":"implement-session","rollback_owner":"founder-fixture",
    "cleanup_stop_evidence_ref":"private-fixture","accepted_bounded_residual_risk_ref":"private-fixture",
    "synthetic_fixture_label":"fixture","founder_signed_preflight_approval_ref":"private-fixture",
    "excluded_inventory_evidence_ref":"private-fixture","isolation_evidence_ref":"private-fixture",
    "read_only_iam_evidence_ref":"private-fixture","budget_guard_ref":"private-fixture",
    "artifact_provenance_ref":"private-fixture","rollback_evidence_ref":"private-fixture",
    "restore_evidence_ref":"private-fixture","ci_exact_head_evidence_ref":"private-fixture",
    "agent_reviews":{"technical":{"run_id":"tech-session","sha256":"5"*64},"security":{"run_id":"security-session","sha256":"6"*64}}
}


def review(kind, packet=PACKET):
    return {"kind":kind,"actor_kind":"ai-subagent","model":"GPT-6.2 Astra","reasoning":"ultra",
            "run_id":packet["agent_reviews"][kind]["run_id"],"profile":solo.PROFILE,"manifest":packet["manifest"],
            "verdict":"technical-pass-for-read-only-qualification","human_approval":False,
            "deployment_authorized":False,"blocking_findings":[],"source_evidence_refs":["fixture-source"],
            "reviewed_at_utc":stamp(NOW-datetime.timedelta(minutes=5)),"valid_until_utc":ENV["SOLO_WINDOW_END_UTC"],"findings":[],"residual_risks":[]}


class QualificationTests(unittest.TestCase):
    def test_exact_founder_request_and_actual_approval(self):
        solo.request(ENV, NOW)
        solo.approval(HISTORY, ENV)

    def test_reject_auto_nonmain_rerun_unprotected_or_agent_dispatch(self):
        for change in ({"GITHUB_EVENT_NAME":"push"},{"GITHUB_REF":"refs/heads/draft"},
                       {"GITHUB_RUN_ATTEMPT":"2"},{"SOLO_REF_PROTECTED":"false"},
                       {"GITHUB_ACTOR_ID":"99"},{"GITHUB_REPOSITORY_OWNER_ID":"99"},{"SOLO_TRIGGERING_ACTOR":"agent"},
                       {"STAGE_ENABLED":""},{"SOLO_FOUNDER_ID":""}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.request({**ENV,**change}, NOW)

    def test_distinct_solo_configuration(self):
        for change in ({"STAGE_PROJECT":"protected-fixture","STAGE_SERVICE_ACCOUNT":"aion-solo-preflight@protected-fixture.iam.gserviceaccount.com"},
                       {"STAGE_REVIEW_BUCKET":"protected-state"},{"STAGE_STATE_BUCKET":"protected-review"},
                       {"STAGE_WIF":EXCLUDED["protected_staging"]["wif_provider"]},
                       {"STAGE_SERVICE_ACCOUNT":"deploy@solo-fixture.iam.gserviceaccount.com"},
                       {"SOLO_EXCLUDED_TARGETS_JSON":"{}"}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.request({**ENV,**change}, NOW)

    def test_window_cost_and_digest_pair_required(self):
        for change in ({"SOLO_WINDOW_END_UTC":stamp(NOW-datetime.timedelta(seconds=1))},
                       {"SOLO_COST_CAP_USD":"0"},{"SOLO_COST_CAP_USD":"NaN"},{"SOLO_COST_CAP_USD":""},
                       {"STAGE_PRIOR_IMAGE":A},{"STAGE_CANDIDATE_IMAGE":"ghcr.io/ceoloo/aion-runtime:latest"},
                       {"STAGE_PRIOR_SHA":"abc"},{"STAGE_PACKET_SHA":""}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.request({**ENV,**change}, NOW)

    def test_actual_founder_approval_bound_to_scope_and_run(self):
        for change in ({"state":"rejected"},{"comment":"LGTM"},
                       {"comment":solo.approval_comment({**ENV,"GITHUB_RUN_ID":"10002"})},
                       {"user":{"id":42,"login":"founder-fixture","type":"Bot"}},
                       {"user":{"id":99,"login":"owner-other","type":"User"}},
                       {"environments":[{"name":"staging","id":73}]},
                       {"environments":[{"name":solo.ENVIRONMENT,"id":74}]}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.approval([{**HISTORY[0],**change}], ENV)
        for history in ([], HISTORY+HISTORY):
            with self.assertRaises(solo.GuardError):
                solo.approval(history, ENV)

    def test_ratified_unchanged_policy_only(self):
        valid = "# ADR-022: Solo Founder Governance — isolated synthetic staging only\n- **Status:** Accepted policy; no environment, expenditure, execution or release authorized by this ADR\n" + solo.PROFILE
        solo.adr(valid)
        with self.assertRaises(solo.GuardError):
            solo.adr(valid.replace("Accepted policy","Proposed policy"))
        solo.adr_ancestry({"status":"ahead","merge_base_commit":{"sha":ENV["SOLO_POLICY_DOCS_COMMIT"]}},ENV)
        with self.assertRaises(solo.GuardError):
            solo.adr_ancestry({"status":"diverged","merge_base_commit":{"sha":"1"*40}},ENV)

    def test_packet_binds_qualification_only(self):
        solo.packet(PACKET, ENV)
        for change in ({"deployment_authorized":True},{"production_authorized":True},{"qualification_only":False},
                       {"environment":"staging"},{"profile":"regular-staging"},{"project":"other-fixture"},
                       {"cost_ceiling_usd":2},{"rollback_qualification":"source-only"},
                       {"decision":"approved-deploy"},{"requested_actions":["deploy"]}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.packet({**PACKET,**change},ENV)
        with self.assertRaises(solo.GuardError):
            solo.packet({**PACKET,"read_only_iam_evidence_ref":""},ENV)

    def test_every_isolation_flag_and_distinct_agent_record_required(self):
        for flag in solo.ISOLATION:
            with self.subTest(flag=flag), self.assertRaises(solo.GuardError):
                solo.packet({**PACKET,"isolation":{**PACKET["isolation"],flag:False}},ENV)
        duplicate = copy.deepcopy(PACKET)
        duplicate["agent_reviews"]["security"]["run_id"] = duplicate["agent_reviews"]["technical"]["run_id"]
        with self.assertRaises(solo.GuardError):
            solo.packet(duplicate,ENV)
        duplicate = copy.deepcopy(PACKET)
        duplicate["implementation_run_id"] = duplicate["agent_reviews"]["technical"]["run_id"]
        with self.assertRaises(solo.GuardError):
            solo.packet(duplicate,ENV)
        duplicate = copy.deepcopy(PACKET)
        duplicate["agent_reviews"]["security"]["sha256"] = duplicate["agent_reviews"]["technical"]["sha256"]
        with self.assertRaises(solo.GuardError):
            solo.packet(duplicate,ENV)

    def test_agent_evidence_exact_scope_no_human_authority(self):
        for kind in ("technical","security"):
            solo.agent_review(review(kind),kind,PACKET,PACKET["agent_reviews"],ENV)
        for change in ({"human_approval":True},{"deployment_authorized":True},{"actor_kind":"human"},
                       {"model":"other"},{"reasoning":"low"},{"blocking_findings":["blocking issue"]},
                       {"manifest":{**MANIFEST,"core_commit":"7"*40}},{"run_id":"other-session"},
                       {"valid_until_utc":stamp(NOW-datetime.timedelta(minutes=1))}):
            with self.subTest(change=change), self.assertRaises(solo.GuardError):
                solo.agent_review({**review("technical"),**change},"technical",PACKET,PACKET["agent_reviews"],ENV)

    def test_read_exact_distinct_record_hashes(self):
        packet=copy.deepcopy(PACKET)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for kind in ("technical","security"):
                raw=json.dumps(review(kind,packet)).encode()
                (root/kind).write_bytes(raw)
                packet["agent_reviews"][kind]["sha256"]=hashlib.sha256(raw).hexdigest()
            (root/"packet").write_text(json.dumps(packet))
            solo.read_reviews(*(str(root/k) for k in ("packet","technical","security")),ENV)
            (root/"security").write_text("{}")
            with self.assertRaises(solo.GuardError):
                solo.read_reviews(*(str(root/k) for k in ("packet","technical","security")),ENV)

    def test_exact_source_tree_not_just_commit(self):
        refs=solo.source_trees(PACKET, ENV)
        self.assertEqual(len(refs),5)
        for _, commit, tree in refs:
            solo.tree({"sha":commit,"tree":{"sha":tree}},commit,tree)
            with self.assertRaises(solo.GuardError):
                solo.tree({"sha":commit,"tree":{"sha":"0"*40}},commit,tree)

    def test_profile_workflow_has_no_deploy_or_mutation(self):
        text=(path.parents[1]/".github/workflows/qualify-solo-synthetic-staging.yml").read_text()
        self.assertIn("environment: solo-staging-synthetic",text)
        self.assertIn("workflow_dispatch:",text)
        self.assertNotIn("  push:",text)
        self.assertNotIn("terraform apply ",text)
        self.assertNotIn("gcloud run services update ",text)
        self.assertNotIn("gcloud run jobs execute ",text)
        self.assertNotIn("actions: write",text)
        self.assertIn("gh api --method GET",text)
        self.assertIn("terraform init -backend=false",text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
