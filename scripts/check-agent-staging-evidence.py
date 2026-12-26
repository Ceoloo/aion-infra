#!/usr/bin/env python3
"""Offline shape check for a staging review bundle; never deploys or authorizes."""
import json
import re
import sys
from pathlib import Path

REQUIRED = ("identity_isolation", "approval_denial", "offline_execution",
            "reconciliation", "resource_admission", "backup_restore",
            "rollback", "outcome_evidence")


def validate(bundle):
    errors = []
    if not isinstance(bundle, dict):
        return ["expected an object"]
    if bundle.get("environment") != "staging":
        errors.append("only staging review bundles supported")
    if bundle.get("production_authorized") is not False:
        errors.append("production_authorized must be false")
    for field in ("runtime_digest", "rollback_digest"):
        value = bundle.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
            errors.append(f"{field}: immutable digest required")
    if bundle.get("runtime_digest") == bundle.get("rollback_digest"):
        errors.append("rollback digest must identify a distinct artifact")
    for field in ("runtime_commit", "core_commit", "data_commit", "agent_os_commit"):
        value = bundle.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
            errors.append(f"{field}: full commit required")
    gates = bundle.get("gates")
    if not isinstance(gates, dict):
        return errors + ["gates object required"]
    for name in REQUIRED:
        gate = gates.get(name)
        if not isinstance(gate, dict) or gate.get("status") != "pass":
            errors.append(f"{name}: passing evidence missing")
            continue
        if not isinstance(gate.get("evidence_ref"), str) or not gate["evidence_ref"].strip():
            errors.append(f"{name}: evidence reference missing")
    return errors


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/check-agent-staging-evidence.py bundle.json", file=sys.stderr)
        return 2
    try:
        bundle = json.loads(Path(sys.argv[1]).read_text())
        errors = validate(bundle)
    except (OSError, ValueError):
        print("Invalid bundle input", file=sys.stderr)
        return 2
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print("Shape complete; evidence authenticity, reviewer approval and deployment gates remain unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
