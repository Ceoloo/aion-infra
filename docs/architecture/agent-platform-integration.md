# Deployment integration for sovereign agents — proposed

Preserve the current provider-neutral Runtime image contract, migration entrypoint, readiness, and human deployment gate. New satellites are independently versioned artifacts, not imports or replacements for Runtime. Do not change production Compose/Terraform or secrets in this phase.

## Staging profile design
- Local first: isolated private network, Runtime + disposable Postgres + deterministic Agent OS fixture; optional Compute inspection only; no external mutation.
- Add Sentinel test identity service only through existing opt-in handoff and reviewed migrations. No internet-facing worker ports or unrestricted SSH; deny egress by default and allow only approved non-proprietary tasks.
- Pin immutable image digests and dependency lock; separate app/migration/worker identities, inject secrets through approved mechanisms, no shared admin credentials. Record artifact provenance/SBOM and security review.
- Health/readiness per component; bounded shutdown and worker drain; collect redacted logs and evidence. Local failure must not break existing Runtime revenue workflows.
- Backup and restore into isolated environment; preserve rollback digests; forward-fix schema per existing contract. Remote dispatch and multi-node provisioning require separate acceptance.

## Release gate
Authorized maintainer reviews exact staging artifact, migrations, network ACL, isolation, restore/rollback drill, cost and outcome evidence. Existing production environment reviewers must approve. Never bypass a 403 or activate a feature because documentation merged.

## Cross-repository invariants
- Proposed architecture; requires ratification in aion-docs before implementation or activation. Existing ADR-002, ADR-003, ADR-016 and platform contract lock remain binding.
- Core decides; Runtime is the sole governed command ingress; Data persists canonical truth. Satellites are authenticated clients/adapters, never alternative authorization authorities.
- Use existing tenant, actor, run, execution and approval identifiers and pinned contracts. Never trust client-asserted tenant or role. Fail closed on missing/stale authority; no public inference for protected data.
- No production activation, migration, remote execution, or credential changes are authorized by this document.
- Shared proposal: https://github.com/Ceoloo/aion-docs/blob/architecture/sovereign-platform-consolidation/architecture/agent-platform-consolidation.md
