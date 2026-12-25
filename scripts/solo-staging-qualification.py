#!/usr/bin/env python3
"""Solo founder synthetic-only qualification guard. No deploy or cloud write."""
import datetime
import decimal
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("reviewed_staging", Path(__file__).with_name("reviewed-staging-release.py"))
reviewed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewed)
require = reviewed.require
GuardError = reviewed.GuardError
PROFILE = "solo-founder-synthetic-staging-v1"
ENVIRONMENT = "solo-staging-synthetic"
NONE = "NONE_CONFIRMED"
WIF = re.compile(r"projects/[0-9]+/locations/global/workloadIdentityPools/[a-z0-9-]+/providers/[a-z0-9-]+")
UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
IDENTITY = re.compile(r"[1-9][0-9]*")


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate private record key")
            result[key] = value
        return result
    def invalid(_):
        raise GuardError("invalid numeric evidence")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def utc(value):
    require(isinstance(value, str) and UTC.fullmatch(value), "explicit UTC window required")
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def budget(value):
    require(not isinstance(value, bool), "approved budget must be numeric")
    try:
        amount = decimal.Decimal(str(value))
    except decimal.InvalidOperation:
        raise GuardError("approved budget must be numeric") from None
    require(amount.is_finite() and amount > 0, "approved budget must be positive")
    return amount


def exclusions(env):
    raw = env["SOLO_EXCLUDED_TARGETS_JSON"]
    data = parse_json(raw)
    require(isinstance(data, dict) and set(data) == {"protected_staging", "production"}, "separate exclusion inventory required")
    fields = {"project": reviewed.PROJECT, "state_bucket": reviewed.BUCKET,
              "review_bucket": reviewed.BUCKET, "wif_provider": WIF}
    ours = {"project": env["STAGE_PROJECT"], "state_bucket": env["STAGE_STATE_BUCKET"],
            "review_bucket": env["STAGE_REVIEW_BUCKET"], "wif_provider": env["STAGE_WIF"]}
    for existing in data.values():
        require(isinstance(existing, dict) and set(existing) == set(fields), "incomplete excluded-target inventory")
        if existing["project"] == NONE:
            require(all(v == NONE for v in existing.values()), "inconsistent absent GCP target")
        for key, value in existing.items():
            require(isinstance(value, str) and (value == NONE or fields[key].fullmatch(value)), "invalid excluded-target reference")
            if value == NONE:
                continue
            if key.endswith("bucket"):
                require(value not in (ours["state_bucket"], ours["review_bucket"]), "protected bucket reuse forbidden")
            else:
                require(value != ours[key], "protected project or identity reuse forbidden")
    return digest(raw)


def request(env, now=None):
    reviewed.request(env)
    require(env.get("GITHUB_REPOSITORY", "").lower() == "ceoloo/aion-infra", "unexpected repository")
    require(env.get("SOLO_REF_PROTECTED") == "true", "protected main required")
    require(env.get("GITHUB_RUN_ATTEMPT") == "1", "reruns not permitted")
    founder = env.get("SOLO_FOUNDER_ID", "")
    require(isinstance(founder, str) and IDENTITY.fullmatch(founder), "founder identity not configured")
    require(founder == env.get("GITHUB_REPOSITORY_OWNER_ID") == env.get("GITHUB_ACTOR_ID"), "repository-owner founder must initiate")
    login = env.get("SOLO_FOUNDER_LOGIN", "").lower()
    require(bool(login) and login == env.get("GITHUB_ACTOR", "").lower() ==
            env.get("SOLO_TRIGGERING_ACTOR", "").lower(), "founder login mismatch")
    require(IDENTITY.fullmatch(env.get("SOLO_ENVIRONMENT_ID", "")), "dedicated Environment ID required")
    require(IDENTITY.fullmatch(env.get("GITHUB_RUN_ID", "")), "run identity missing")
    require(reviewed.SHA.fullmatch(env.get("SOLO_POLICY_DOCS_COMMIT", "")), "accepted policy commit required")
    require(reviewed.SHA.fullmatch(env.get("SOLO_INFRA_TREE_SHA", "")), "exact Infra checkout tree required")
    require(WIF.fullmatch(env["STAGE_WIF"]), "dedicated solo WIF required")
    require(env["STAGE_SERVICE_ACCOUNT"].split("@", 1)[0] == "aion-solo-preflight", "dedicated read-only preflight identity required")
    exclusions(env)
    start, end = utc(env["SOLO_WINDOW_START_UTC"]), utc(env["SOLO_WINDOW_END_UTC"])
    require(start <= (now or datetime.datetime.now(datetime.timezone.utc)) < end, "outside approved solo window")
    budget(env["SOLO_COST_CAP_USD"])


def approval_comment(env):
    return f"APPROVE SOLO-STAGING PREFLIGHT {env['STAGE_PACKET_SHA']} {env['STAGE_PLAN_SHA']} RUN {env['GITHUB_RUN_ID']}"


def approval(history, env):
    require(isinstance(history, list) and len(history) == 1, "one actual dedicated Environment review required")
    item = history[0]
    require(isinstance(item, dict) and item.get("state") == "approved", "founder approval absent or denied")
    who, environments = item.get("user"), item.get("environments")
    require(isinstance(who, dict) and who.get("type") == "User" and type(who.get("id")) is int
            and str(who["id"]) == env["SOLO_FOUNDER_ID"] and
            str(who.get("login", "")).lower() == env["SOLO_FOUNDER_LOGIN"].lower(), "review is not the configured founder human account")
    require(isinstance(environments, list) and len(environments) == 1 and isinstance(environments[0], dict),
            "review must cover only the dedicated Environment")
    target = environments[0]
    require(target.get("name") == ENVIRONMENT and type(target.get("id")) is int
            and str(target["id"]) == env["SOLO_ENVIRONMENT_ID"], "reviewed Environment identity mismatch")
    require(isinstance(item.get("comment"), str) and item["comment"].strip() == approval_comment(env),
            "founder review must bind exact packet, plan and run IDs")


def adr_ancestry(payload, env):
    require(isinstance(payload, dict) and payload.get("status") in ("ahead", "identical")
            and isinstance(payload.get("merge_base_commit"), dict)
            and payload["merge_base_commit"].get("sha") == env["SOLO_POLICY_DOCS_COMMIT"],
            "policy commit is not on Docs main")


def adr(text):
    require("# ADR-022: Solo Founder Governance — isolated synthetic staging only" in text.splitlines()
            and "- **Status:** Accepted policy; no environment, expenditure, execution or release authorized by this ADR" in text.splitlines()
            and PROFILE in text, "accepted solo policy not found")


def reviewed_manifest(payload, env):
    manifest = payload.get("manifest")
    require(isinstance(manifest, dict), "exact source and artifact matrix required")
    expected = {"infra_commit": env["GITHUB_SHA"], "infra_tree": env["SOLO_INFRA_TREE_SHA"], "runtime_commit": env["STAGE_CANDIDATE_SHA"],
                "policy_docs_commit": env["SOLO_POLICY_DOCS_COMMIT"], "candidate_image": env["STAGE_CANDIDATE_IMAGE"],
                "prior_image": env["STAGE_PRIOR_IMAGE"], "prior_runtime_commit": env["STAGE_PRIOR_SHA"],
                "plan_sha256": env["STAGE_PLAN_SHA"]}
    for key, value in expected.items():
        require(manifest.get(key) == value, "review manifest mismatch: " + key)
    for key in ("core_commit", "data_commit", "sentinel_commit", "core_tree", "data_tree", "sentinel_tree", "runtime_tree", "policy_docs_tree"):
        require(isinstance(manifest.get(key), str) and reviewed.SHA.fullmatch(manifest[key]), "missing full dependency ref")
    return manifest


ISOLATION = (
    "synthetic_fixtures_only", "no_production_customer_or_public_data",
    "private_db", "isolated_keycloak", "default_deny_egress_verified",
    "no_public_inference", "no_remote_compute", "no_forge_workers",
    "no_connector_mutations", "read_only_preflight_identity", "private_review_store",
    "hard_spend_ceiling_verified", "resource_caps_quotas_verified", "automatic_stop_cleanup_verified",
    "verified_private_network_tls", "no_shared_protected_state_or_credentials",
)


def packet(payload, env):
    require(isinstance(payload, dict), "solo private packet missing")
    expected = {
        "profile": PROFILE, "environment": ENVIRONMENT, "qualification_only": True,
        "deployment_authorized": False, "production_authorized": False,
        "change_ticket": env["STAGE_CHANGE"], "project": env["STAGE_PROJECT"], "region": env["REGION"],
        "founder_github_id": env["SOLO_FOUNDER_ID"], "founder_github_login": env["SOLO_FOUNDER_LOGIN"],
        "decision": "approved-read-only-synthetic-qualification",
        "excluded_targets_sha256": exclusions(env),
        "rollback_qualification": "exact-image-pair-passed",
    }
    for key, value in expected.items():
        require(payload.get(key) == value and type(payload.get(key)) is type(value), "solo packet mismatch: " + key)
    reviewed_manifest(payload, env)
    window = payload.get("approved_window_utc")
    require(isinstance(window, dict) and window.get("start") == env["SOLO_WINDOW_START_UTC"]
            and window.get("end") == env["SOLO_WINDOW_END_UTC"], "owner-reviewed window mismatch")
    require(budget(payload.get("cost_ceiling_usd")) == budget(env["SOLO_COST_CAP_USD"]), "owner-reviewed budget mismatch")
    require(payload.get("requested_actions") == ["read-private-qualification-records", "verify-pinned-source-trees", "parse-saved-plan-locally", "read-prior-revision-metadata"], "requested action scope mismatch")
    require(isinstance(payload.get("implementation_run_id"), str) and payload["implementation_run_id"].strip(), "implementation run provenance missing")
    controls = payload.get("isolation")
    require(isinstance(controls, dict) and all(controls.get(key) is True for key in ISOLATION),
            "synthetic isolation evidence missing")
    for key in ("synthetic_fixture_label", "founder_signed_preflight_approval_ref", "excluded_inventory_evidence_ref",
                "isolation_evidence_ref", "read_only_iam_evidence_ref", "budget_guard_ref",
                "artifact_provenance_ref", "rollback_evidence_ref", "restore_evidence_ref", "ci_exact_head_evidence_ref",
                "rollback_owner", "cleanup_stop_evidence_ref", "accepted_bounded_residual_risk_ref"):
        require(isinstance(payload.get(key), str) and payload[key].strip(), "reviewed evidence reference missing: " + key)
    entries = payload.get("agent_reviews")
    require(isinstance(entries, dict) and set(entries) == {"technical", "security"}, "two Astra evidence records required")
    for entry in entries.values():
        require(isinstance(entry, dict) and isinstance(entry.get("run_id"), str) and entry["run_id"].strip()
                and isinstance(entry.get("sha256"), str) and reviewed.HASH.fullmatch(entry["sha256"]), "agent evidence reference invalid")
    require(len({entries["technical"]["run_id"], entries["security"]["run_id"], payload["implementation_run_id"]}) == 3 and
            entries["technical"]["sha256"] != entries["security"]["sha256"], "agent reviews must differ from implementation and each other")
    return entries


def agent_review(record, kind, payload, refs, env):
    require(isinstance(record, dict), "agent evidence missing")
    expected = {
        "kind": kind, "actor_kind": "ai-subagent", "model": "GPT-6.2 Astra", "reasoning": "ultra",
        "run_id": refs[kind]["run_id"], "profile": PROFILE, "manifest": reviewed_manifest(payload, env),
        "verdict": "technical-pass-for-read-only-qualification", "human_approval": False,
        "deployment_authorized": False, "blocking_findings": [],
    }
    for key, value in expected.items():
        require(record.get(key) == value and type(record.get(key)) is type(value), "agent evidence mismatch: " + key)
    observed, valid_until = utc(record.get("reviewed_at_utc")), utc(record.get("valid_until_utc"))
    require(observed <= datetime.datetime.now(datetime.timezone.utc) < valid_until <= utc(env["SOLO_WINDOW_END_UTC"]), "agent review stale or outside approved window")
    require(isinstance(record.get("findings"), list) and isinstance(record.get("residual_risks"), list), "review findings/residual risks missing")
    require(isinstance(record.get("source_evidence_refs"), list) and bool(record["source_evidence_refs"])
            and all(isinstance(ref, str) and ref.strip() for ref in record["source_evidence_refs"]), "actual technical evidence links required")


def source_trees(payload, env):
    manifest = reviewed_manifest(payload, env)
    return [("aion-core", manifest["core_commit"], manifest["core_tree"]),
            ("aion-data", manifest["data_commit"], manifest["data_tree"]),
            ("aion-runtime", manifest["runtime_commit"], manifest["runtime_tree"]),
            ("AION-SENTINEL", manifest["sentinel_commit"], manifest["sentinel_tree"]),
            ("aion-docs", manifest["policy_docs_commit"], manifest["policy_docs_tree"])]


def tree(payload, commit, tree_sha):
    require(isinstance(payload, dict) and payload.get("sha") == commit and isinstance(payload.get("tree"), dict) and payload["tree"].get("sha") == tree_sha, "reviewed source commit/tree mismatch")


def read_reviews(packet_path, technical_path, security_path, env):
    payload = parse_json(Path(packet_path).read_text())
    refs = packet(payload, env)
    for kind, path in (("technical", technical_path), ("security", security_path)):
        raw = Path(path).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == refs[kind]["sha256"], "agent evidence checksum mismatch")
        agent_review(parse_json(raw), kind, payload, refs, env)


def main():
    try:
        mode = sys.argv[1]
        env = os.environ
        request(env)
        if mode == "request":
            print("Solo synthetic qualification inputs valid. No deployment authority.")
        elif mode == "approval":
            approval(parse_json(sys.stdin.read()), env)
            print("Exact founder-account Environment approval readback verified for this preflight run.")
        elif mode == "adr-ancestry":
            adr_ancestry(parse_json(sys.stdin.read()), env)
        elif mode == "adr":
            adr(sys.stdin.read())
            print("Accepted solo policy content verified; no execution/release authorization.")
        elif mode == "packet":
            refs = packet(parse_json(sys.stdin.read()), env)
            print("SOLO_TECH_REVIEW_SHA=" + refs["technical"]["sha256"])
            print("SOLO_SECURITY_REVIEW_SHA=" + refs["security"]["sha256"])
        elif mode == "source-refs":
            payload = parse_json(sys.stdin.read())
            packet(payload, env)
            for repo, commit, tree_sha in source_trees(payload, env):
                print(repo, commit, tree_sha)
        elif mode == "tree":
            tree(parse_json(sys.stdin.read()), sys.argv[2], sys.argv[3])
        elif mode == "reviews":
            read_reviews(*sys.argv[2:5], env)
            print("Distinct technical/security record hashes and exact artifact bindings verified, not human signatures.")
        elif mode == "plan":
            reviewed.plan(parse_json(sys.stdin.read()), env)
            print("Reviewed prior no-change plan parsed; no apply.")
        elif mode == "service":
            print(reviewed.service(parse_json(sys.stdin.read())))
        elif mode == "revision":
            reviewed.revision(parse_json(sys.stdin.read()), env["STAGE_PRIOR_IMAGE"], env["STAGE_PRIOR_SHA"], sys.argv[2])
            print("Prior Cloud Run revision metadata matches; no service invocation.")
        else:
            raise GuardError("unsupported check")
    except GuardError as exc:
        print("Solo qualification guard: " + str(exc), file=sys.stderr)
        return 1
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, OverflowError, OSError, decimal.InvalidOperation):
        print("Solo qualification guard: invalid or missing private input", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
