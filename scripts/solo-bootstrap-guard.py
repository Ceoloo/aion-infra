#!/usr/bin/env python3
"""Offline structural checks only. No cloud authentication, commands or mutation."""
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "providers/gcp/terraform/environments/solo-synthetic-baseline/main.tf.json"
WORKLOAD = ROOT / "providers/gcp/terraform/modules/solo-synthetic-workloads/main.tf.json"
PROFILE = "solo-founder-synthetic-staging-v1"
REGION = "us-central1"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def known_addresses():
    base = load(BASELINE)["resource"]
    work = load(WORKLOAD)["resource"]
    addresses = {f"{kind}.{name}": cfg for kind, group in base.items() for name, cfg in group.items()}
    addresses.update({f"module.runtime.{kind}.{name}": cfg for kind, group in work.items() for name, cfg in group.items()})
    return addresses


def strict_time(value):
    return dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def deadline_state(packet, now, approved_target, approved_window_minutes, approved_cleanup_minutes):
    """Pure deadline evaluation; an independent runner must act and be separately authorized."""
    if packet.get("profile") != PROFILE or packet.get("region") != REGION:
        return "BLOCK_INVALID_TARGET"
    if not re.fullmatch(r"aion-solo-[a-z0-9-]{4,20}", str(packet.get("project_id", ""))):
        return "BLOCK_INVALID_TARGET"
    if not re.fullmatch(r"[0-9]{6,20}", str(packet.get("project_number", ""))):
        return "BLOCK_INVALID_TARGET"
    if (not isinstance(approved_target, str) or not re.fullmatch(r"[1-9][0-9]{0,3}[.]00", approved_target)
            or packet.get("cost_target_usd") != approved_target or packet.get("hard_cap_claimed") is not False):
        return "BLOCK_COST_SCOPE"
    try:
        start, end = strict_time(packet["window_start"]), strict_time(packet["window_end"])
    except (KeyError, TypeError, ValueError):
        return "BLOCK_INVALID_WINDOW"
    if (type(approved_window_minutes) is not int or type(approved_cleanup_minutes) is not int
            or not 0 < approved_cleanup_minutes < approved_window_minutes
            or end != start + dt.timedelta(minutes=approved_window_minutes)):
        return "BLOCK_INVALID_WINDOW"
    # The output does NOT prove the runner is actually scheduled or authorized.
    if now < start:
        return "BEFORE_WINDOW"
    if now >= end:
        return "OVERDUE_CLEANUP_ESCALATE"
    if now >= end - dt.timedelta(minutes=approved_cleanup_minutes):
        return "CLEANUP_DUE"
    return "WINDOW_OPEN"


def validate_destroy(plan, project_id, project_number):
    """Require an allow-listed, deletion-only solo cleanup plan.
    Shape checks never replace authenticated provider state, reviewed plan hash,
    exact project-number verification, retained-evidence checks or owner approval.
    """
    if not re.fullmatch(r"aion-solo-[a-z0-9-]{4,20}", project_id):
        return ["invalid solo project id"]
    if not re.fullmatch(r"[0-9]{6,20}", project_number):
        return ["invalid expected project number"]
    errors, seen = [], set()
    if not isinstance(plan, dict) or not isinstance(plan.get("resource_changes"), list):
        return ["missing resource_changes"]
    if plan.get("errored") is True:
        return ["plan contains error"]
    known = known_addresses()
    for entry in plan["resource_changes"]:
        if not isinstance(entry, dict):
            errors.append("invalid change record")
            continue
        address = entry.get("address")
        change = entry.get("change", {})
        actions = change.get("actions") if isinstance(change, dict) else None
        if entry.get("mode", "managed") == "data" and actions in (["read"], ["no-op"]):
            continue
        if address not in known or address in seen:
            errors.append(f"unexpected or repeated cleanup address: {address}")
            continue
        seen.add(address)
        if actions == ["no-op"]:
            # A cleanup plan is not complete if managed billable resources
            # remain no-op. Only local terraform_data may be no-op.
            if not str(address).endswith("terraform_data.target_guard"):
                errors.append(f"managed resource retained unexpectedly: {address}")
            continue
        if actions != ["delete"] or change.get("after") is not None:
            errors.append(f"not delete-only: {address}")
            continue
        before = change.get("before")
        if not isinstance(before, dict):
            errors.append(f"missing former resource values: {address}")
            continue
        original = known[address]
        if address.startswith("terraform_data.") or ".terraform_data." in address:
            continue
        actual_project = before.get("project")
        if actual_project is None and address == "google_service_networking_connection.psa":
            network = str(before.get("network", ""))
            if f"projects/{project_id}/global/networks/aion-solo-vpc" not in network:
                errors.append(f"wrong project network: {address}")
        elif actual_project != project_id:
            errors.append(f"wrong target project: {address}")
        for key in ("name", "secret_id", "repository_id", "account_id", "region", "location", "role"):
            wanted = original.get(key)
            if isinstance(wanted, str) and "${" not in wanted and before.get(key) != wanted:
                errors.append(f"mismatched {key}: {address}")
        if address == "google_sql_database_instance.postgres" and before.get("region") != REGION:
            errors.append("wrong SQL region")
    if not any(isinstance(e, dict) and e.get("change", {}).get("actions") == ["delete"] for e in plan["resource_changes"]):
        errors.append("no deletion in cleanup plan")
    return errors


def main():
    if len(sys.argv) != 5 or sys.argv[1] != "destroy-shape":
        raise SystemExit("Usage: solo-bootstrap-guard.py destroy-shape <private-plan.json> <approved-project-id> <approved-project-number>")
    # Keep plan JSON private; emit diagnostics rather than printing contents.
    plan, project_id, project_number = load(sys.argv[2]), sys.argv[3], sys.argv[4]
    errors = validate_destroy(plan, project_id, project_number)
    if errors:
        print("BLOCKED cleanup-plan shape:", "; ".join(errors))
        return 1
    print("Cleanup plan shape only: deletion allowlist passed. No authorization or provider action.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
