#!/usr/bin/env python3
"""Offline shape and exact-input checks. Never grants authorization or contacts GCP."""
import datetime
import json
import math
import os
import re
import sys


class GuardError(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise GuardError(reason)


REPO = "ghcr.io/ceoloo/aion-runtime"
IMAGE = re.compile(re.escape(REPO) + r"@sha256:[a-f0-9]{64}")
SHA = re.compile(r"[a-f0-9]{40}")
HASH = re.compile(r"[a-f0-9]{64}")
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
BUCKET = re.compile(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")
REGION = re.compile(r"[a-z]+-[a-z]+[0-9]+")
REVISION = re.compile(r"aion-staging-runtime-[a-z0-9-]+")


def request(env):
    def field(key, regex):
        value = env.get(key, "")
        require(isinstance(value, str) and regex.fullmatch(value), key + " invalid or missing")
        return value

    require(env.get("GITHUB_EVENT_NAME") == "workflow_dispatch", "manual dispatch required")
    require(env.get("GITHUB_REF") == "refs/heads/main", "main only")
    require(env.get("STAGE_ENABLED") == "true", "reviewed staging release disabled")
    for key in ("STAGE_CANDIDATE_IMAGE", "STAGE_PRIOR_IMAGE"):
        field(key, IMAGE)
    for key in ("STAGE_CANDIDATE_SHA", "STAGE_PRIOR_SHA", "GITHUB_SHA"):
        field(key, SHA)
    for key in ("STAGE_PLAN_SHA", "STAGE_PACKET_SHA"):
        field(key, HASH)
    require(env["STAGE_CANDIDATE_IMAGE"] != env["STAGE_PRIOR_IMAGE"], "candidate and prior digest must differ")
    require(env["STAGE_CANDIDATE_SHA"] != env["STAGE_PRIOR_SHA"], "candidate and prior source must differ")
    field("STAGE_CHANGE", re.compile(r"AIO-[0-9]+"))
    project = field("STAGE_PROJECT", PROJECT)
    require(project != env.get("STAGE_PRODUCTION_PROJECT"), "production project forbidden")
    field("REGION", REGION)
    state = field("STAGE_STATE_BUCKET", BUCKET)
    review = field("STAGE_REVIEW_BUCKET", BUCKET)
    require(state != review, "use a separate restricted review bucket")
    require(bool(env.get("STAGE_WIF") and env.get("STAGE_SERVICE_ACCOUNT")), "staging identity configuration missing")
    require(env["STAGE_SERVICE_ACCOUNT"].endswith("@" + project + ".iam.gserviceaccount.com"), "non-staging service account")


def packet(payload, env):
    require(isinstance(payload, dict), "reviewed packet must be an object")
    expected = {
        "environment": "staging", "production_authorized": False,
        "infra_commit": env["GITHUB_SHA"], "project": env["STAGE_PROJECT"],
        "region": env["REGION"], "change_ticket": env["STAGE_CHANGE"],
        "plan_sha256": env["STAGE_PLAN_SHA"],
        "candidate_image": env["STAGE_CANDIDATE_IMAGE"],
        "candidate_git_sha": env["STAGE_CANDIDATE_SHA"],
        "prior_image": env["STAGE_PRIOR_IMAGE"],
        "prior_git_sha": env["STAGE_PRIOR_SHA"],
        "rollback_qualification": "exact-image-pair-passed",
        "decision": "approved-isolated-staging-test-only",
    }
    for key, value in expected.items():
        require(payload.get(key) == value and type(payload.get(key)) is type(value), "reviewed packet mismatch: " + key)
    roles = payload.get("reviewers")
    require(isinstance(roles, dict), "named reviewers required")
    for key in ("operator", "maintainer", "independent_security"):
        require(isinstance(roles.get(key), str) and roles[key].strip(), "missing named reviewer")
    require(roles["independent_security"] not in (roles["operator"], roles["maintainer"]), "independent security reviewer required")
    for key in ("rollback_evidence_ref", "artifact_provenance_ref", "signed_approval_ref", "restore_evidence_ref", "security_review_ref", "maintainer_review_ref", "operator_review_ref"):
        require(isinstance(payload.get(key), str) and payload[key].strip(), "reviewed evidence reference missing")
    cost = payload.get("cost_ceiling_usd")
    require(type(cost) in (int, float) and math.isfinite(cost) and cost > 0, "approved cost ceiling missing")
    window = payload.get("approved_window_utc")
    require(isinstance(window, dict), "approved window missing")
    try:
        times = [window.get(k) for k in ("start", "end")]
        require(all(isinstance(t, str) and t.endswith("Z") for t in times), "UTC approval window required")
        start, end = [datetime.datetime.fromisoformat(t.replace("Z", "+00:00")) for t in times]
        require(start <= datetime.datetime.now(datetime.timezone.utc) < end, "outside approved staging window")
    except (TypeError, ValueError):
        raise GuardError("invalid staging window") from None
    timestamp = payload.get("candidate_build_time")
    require(isinstance(timestamp, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", timestamp), "artifact build time invalid")
    try:
        datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        raise GuardError("artifact build time invalid") from None
    return timestamp


def plan(payload, env):
    require(isinstance(payload, dict), "saved plan must be an object")
    require(payload.get("terraform_version") == env["TF_VERSION"], "Terraform version mismatch")
    require(payload.get("errored") is not True and payload.get("complete") is not False, "incomplete or errored plan")
    require(not payload.get("deferred_changes"), "deferred changes forbidden")
    variables = payload.get("variables")
    require(isinstance(variables, dict), "saved plan lacks variables")
    # A release plan describes the CURRENT prior config. Terraform must never
    # change the old serving revision's env/GIT_SHA ahead of migration.
    expected = {"project_id": env["STAGE_PROJECT"], "region": env["REGION"],
                "image": env["STAGE_PRIOR_IMAGE"], "git_sha": env["STAGE_PRIOR_SHA"]}
    for key, value in expected.items():
        var = variables.get(key)
        require(isinstance(var, dict) and var.get("value") == value, "saved plan input mismatch: " + key)
    changes = payload.get("resource_changes")
    require(isinstance(changes, list) and bool(changes), "missing existing staging resource inventory")

    def no_change(row):
        require(isinstance(row, dict), "invalid resource change")
        change = row.get("change")
        require(isinstance(change, dict), "invalid resource change")
        require(change.get("actions") == ["no-op"] or
                (row.get("mode") == "data" and change.get("actions") == ["read"]),
                "release plan contains infrastructure changes or drift")

    for row in changes:
        no_change(row)
    drift = payload.get("resource_drift", [])
    require(isinstance(drift, list), "invalid drift data")
    for row in drift:
        no_change(row)
    addresses = {row.get("address") for row in changes
                 if row["change"].get("actions") == ["no-op"]}
    require({"module.runtime.google_cloud_run_v2_service.runtime",
             "module.runtime.google_cloud_run_v2_job.migrate"} <= addresses,
            "preexisting Runtime/migrator not verified as unchanged")


def service(payload):
    status = payload.get("status") if isinstance(payload, dict) else None
    require(isinstance(status, dict), "Cloud Run service status unavailable")
    ready = status.get("latestReadyRevisionName")
    require(isinstance(ready, str) and REVISION.fullmatch(ready), "unexpected staging revision")
    require(status.get("latestCreatedRevisionName") == ready, "newer incomplete revision exists")
    traffic = status.get("traffic")
    require(isinstance(traffic, list) and bool(traffic), "no serving traffic evidence")
    percent = 0
    for row in traffic:
        require(isinstance(row, dict) and type(row.get("percent", 0)) is int, "invalid traffic status")
        share = row.get("percent", 0)
        require(0 <= share <= 100, "invalid traffic percent")
        require(share == 0 or row.get("revisionName") == ready, "traffic split across revisions")
        percent += share
    require(percent == 100, "latest ready revision does not serve all traffic")
    return ready


def revision(payload, expected_image, expected_sha, expected_revision):
    require(isinstance(payload, dict), "Cloud Run revision unavailable")
    meta = payload.get("metadata")
    spec = payload.get("spec")
    status = payload.get("status")
    require(isinstance(meta, dict) and meta.get("name") == expected_revision, "revision name mismatch")
    require(isinstance(status, dict) and isinstance(spec, dict), "revision metadata unavailable")
    actual = status.get("imageDigest")
    require(isinstance(actual, str) and actual.rsplit("@", 1)[-1] == expected_image.rsplit("@", 1)[-1], "resolved serving digest mismatch")
    conditions = status.get("conditions")
    require(isinstance(conditions, list) and any(isinstance(row, dict) and row.get("type") == "Ready" and row.get("status") == "True" for row in conditions), "revision not ready")
    containers = spec.get("containers")
    require(isinstance(containers, list) and len(containers) == 1 and isinstance(containers[0], dict), "unexpected revision container topology")
    entries = containers[0].get("env")
    require(isinstance(entries, list) and
            [row.get("value") for row in entries if isinstance(row, dict) and row.get("name") == "GIT_SHA"] == [expected_sha],
            "revision git SHA mismatch")


def main():
    try:
        mode = sys.argv[1]
        request(os.environ)
        if mode == "request":
            print("Exact staging inputs valid; human authorization remains external.")
        elif mode in ("packet", "build-time"):
            timestamp = packet(json.load(sys.stdin), os.environ)
            if mode == "build-time":
                print("STAGE_BUILD_TIME=" + timestamp)
            else:
                print("Exact packet bindings match. Evidence authenticity and human approval must be reviewed.")
        elif mode == "plan":
            plan(json.load(sys.stdin), os.environ)
            print("Saved plan is an unchanged prior staging baseline.")
        elif mode == "service":
            print(service(json.load(sys.stdin)))
        elif mode == "revision":
            revision(json.load(sys.stdin), sys.argv[2], sys.argv[3], sys.argv[4])
            print("Expected revision digest, configured commit and readiness verified.")
        else:
            raise GuardError("unsupported check")
    except GuardError as exc:
        print("Staging guard: " + str(exc), file=sys.stderr)
        return 1
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, OverflowError):
        # Never dump a secret-bearing plan, packet, or service config.
        print("Staging guard: invalid or incomplete input", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
