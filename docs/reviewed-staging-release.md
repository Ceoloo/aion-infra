# Reviewed GCP staging release qualification (AIO-121) — DRAFT / NOT AUTHORIZED

This is the proposed successor to Infra #26, not a deployment or evidence that the required settings exist. Existing production and VPS workflows are unchanged and are not alternative paths around this gate. All values identifying real projects, accounts, hostnames, keys, tenant fixtures, private plan paths and evidence stay in restricted operator records. No live data, secrets, Keycloak realm, egress network or release artifact was changed.

## Evidence and freeze

| Component | Reviewed candidate (not promoted) | Disposable evidence |
|---|---|---|
| Core #39 | `d609d96517e3fb0bf58f1876f12b1f4c9465b252` | [CI](https://github.com/Ceoloo/aion-core/actions/runs/51454225617) |
| Data #32 | `dc610fc1dd9190f26dac18ad009971f7d9271889` | [CI](https://github.com/Ceoloo/aion-data/actions/runs/51697236390), 0001–0020 with original 0001–0019 checksums |
| Runtime #79 | `01aed552fc8a7bcfc1545aff21bbcd65ac06f82a` | [Full CI](https://github.com/Ceoloo/aion-runtime/actions/runs/51698619610), [grants replay](https://github.com/Ceoloo/aion-runtime/actions/runs/51698619729), PR-only build/boot, never published |
| Sentinel | `b2ff8d26e0a0c2ed3265bb72440f346fc15d80b7` test pin | Review pinned package and overlapping Sentinel #1/#2, Runtime #74/#75, Data #29/#31/#32. Prior disposable Keycloak [probe](https://github.com/Ceoloo/aion-runtime/actions/runs/42413482981) is CI only. |
| Infra | current #26 predecessor + this review-only successor, #20 and #27 separate | Prior staging guard cannot qualify an actual environment. #27 parses evidence shape only. |

Reconcile and ratify the single reachable contract pin lock (including Products) and reviewed commits before publishing any artifact. Build once from exact pinned sources; record OCI manifest digest, full commit, image ID, tested platform, migration/SQL checksum inventory, base/dependency provenance and SBOM; verify signed build attestation and scanner findings. Publish/mirror only the exact boot-certified artifact under separate authorized release approval. A commit-SHA *tag* or a second build from a cache is not proof of identical bytes. Runtime #79's green build was not a publish. Artifact/immutable prior staging digest and candidate digest remain missing until an authorized maintainer records them. Do not use a production SHA, tag, or credentials as a substitute.

## Mandatory approval sequence (human only)

- S1 / AIO-121 and AIO-124: operator identifies **exact isolated nonproduction** GCP project, region, synthetic tenant, scope, network boundaries, cost cap/quotas, access window, abort and recovery owner. No real customers or production fallback.
- S2 / [AIO-122](https://linear.app/aion-empire/issue/AIO-122): named independent human security reviewer signs exact commit/digest and threat/identity/RLS/egress findings. No AI sign-off. Review Data #30 raw SQL scope, least privilege and trusted provisioning. CI is not persistent staging approval.
- S3 / [AIO-123](https://linear.app/aion-empire/issue/AIO-123): authorized human maintainer verifies separate WIF and app/migrator/Keycloak identities, protected GitHub staging Environment with independent required reviewers (including no self-review/bypass), protected main-only OIDC binding, staging-only project/state, actual private plan store, exact plan/packet SHA, restore and rollback qualification. Workflow code cannot establish these settings and a ticket is not permission. No agent may configure review exemptions, credentials, or release enablement.
- S4 / [AIO-124](https://linear.app/aion-empire/issue/AIO-124): named operator explicitly APPROVES the exact private packet, release pair, plan/packet hash, project, budget, scope and time window. Any changed artifact, config, target or authorization resets review. Stage only; no Forge/Herdr workers, remote compute, live connectors, real external side effects, or production.
- S5: named operator assesses actual evidence after the specified staging probes, records approved/denied result and closes only the proven gate. AIO-121 historical Done is a NOT APPROVED decision, not a completed rollout.

## Persistent staging preparation is a separate approved task

The existing Cloud Run module uses PRIVATE_RANGES_ONLY VPC egress; public requests use the default path. Private DB and disabled unauthenticated invocation **do not** enforce default-deny egress. The Terraform staging root currently has no isolated Keycloak realm/TLS/pinned IdP topology or explicit provider-mode configuration. Before release, authorized network/security owners must design and verify allowlisted private DB, controlled realm/JWKS endpoint and approved essential service access, deny other egress (including provider calls/public inference), separate identities, HTTPS CA, short-lived synthetic token (<=5min), MFA + Auth Code/PKCE, no API-key fallback, and disabled Forge/dispatch. Prove this from actual routing/IAM/config and negative probes, not from source descriptions. Do not change these policies in this release-only workflow.

Separately establish a trusted prior staging baseline and capture its actual serving revision/digest/full code SHA. If there is no previous trusted staging baseline, stop and obtain separate bootstrap authorization (no imaginary rollback digest). Restore a staging backup into a separate isolated target, verify ledger and synthetic fixture recovery, capture restore time/fingerprint and role grants. Before the new release, test the **exact prior and candidate immutable image pair** on a disposable post-migration schema: candidate migration 0001–0020, all ledger checksums, actual grant replay and app RLS; prior runtime read/proof with hardened grants, no old migration job; return to candidate. Never run the old grant script over new schema: prior Runtime source was shown to reintroduce UPDATE grants on newly protected tables. Previous-source Data compatibility is not previous-image qualification. Review the new 0017 unique constraint impact with representative synthetic volume and lock/timeout evidence. Failure means no release or automatic image rollback; seek a separately authorized forward fix or isolated restore.

## Restricted release plan (no infrastructure mutation)

The protected `staging` Environment must contain separately scoped, masked secret references:
`GCP_REVIEWED_STAGING_PROJECT_ID`, `GCP_REVIEWED_STAGING_WIF_PROVIDER`,
`GCP_REVIEWED_STAGING_SERVICE_ACCOUNT`, `GCP_REVIEWED_STAGING_STATE_BUCKET`,
`GCP_REVIEWED_STAGING_PRIVATE_REVIEW_BUCKET` (distinct from state; verified private,
encrypted, restricted retention/access), and optional
`GCP_REVIEWED_STAGING_DENIED_PRODUCTION_PROJECT_ID` for a redundant equality check.
These are names only; no values are provisioned. The maintainer must independently
verify nonproduction boundaries even if the optional deny reference is absent.
Only after the external protections are confirmed can the named maintainer
set the reviewed staging Environment variable
`GCP_STAGING_REVIEWED_RELEASES_ENABLED=true`. That is an eligibility switch,
not approval for any dispatch.

The **named maintainer**, in an authorized private planning workspace at the final reviewed Infra main SHA, creates a saved Terraform plan with version 1.9.8 in the exact staging backend using current prior image digest, prior Git SHA, existing build metadata, and existing authorized variables. This release-plan design requires all infrastructure resources unchanged, including existing Runtime and migrator. No creates, updates, replaces, deletes, drift, or deferred actions. A plan changing candidate image/GIT_SHA in environment config may relabel/restart the old image before migration; it is rejected. All topology, Keycloak, firewall, credentials or bootstrap changes belong to a separate exact approved staging plan. Do not produce a plan in CI or print/publish plan JSON: plan binary/JSON may contain credentials.

Review the exact saved plan and packet in the approved private store. Record SHA-256 of each *file*, not ETag. Store private objects using keys
`aion-staging/<infra-main-sha>/<AIO-ticket>/<plan-sha256>.tfplan`
and `aion-staging/<infra-main-sha>/<AIO-ticket>/<packet-sha256>.json`.
The deploy identity must have scoped read access only to reviewed objects; reviewers inspect the restricted signed records before approving the GitHub Environment. Maintain immutable object retention/versioning and no public access; do not use public GitHub artifacts. Checksum verification detects swaps, not whether signatures or underlying claims are authentic.

### Private packet template — placeholders only, never commit the filled record

```json
{
  "environment": "staging",
  "production_authorized": false,
  "infra_commit": "<reviewed full Infra main SHA>",
  "project": "<actual nonproduction project>",
  "region": "<actual reviewed region matching workflow>",
  "change_ticket": "AIO-121",
  "plan_sha256": "<hash of reviewed private saved plan>",
  "candidate_image": "ghcr.io/ceoloo/aion-runtime@sha256:<reviewed digest>",
  "candidate_git_sha": "<full runtime commit SHA>",
  "candidate_build_time": "<UTC YYYY-MM-DDTHH:MM:SSZ from attested build>",
  "prior_image": "ghcr.io/ceoloo/aion-runtime@sha256:<observed prior digest>",
  "prior_git_sha": "<observed full prior Runtime commit>",
  "rollback_qualification": "<only exact-image-pair-passed after actual isolated test>",
  "decision": "<only approved-isolated-staging-test-only after named human approval>",
  "reviewers": {
    "operator": "<named approving person>",
    "maintainer": "<authorized maintainer>",
    "independent_security": "<named independent human reviewer>"
  },
  "risk_and_probe_scope": "<signed exact test scope>",
  "cost_ceiling_usd": "<positive number, not text>",
  "approved_window_utc": {"start":"<UTC start>Z","end":"<UTC end>Z"},
  "security_review_ref": "<private signed evidence>",
  "maintainer_review_ref": "<private signed evidence>",
  "operator_review_ref": "<private signed evidence>",
  "signed_approval_ref": "<private exact signed approval record>",
  "artifact_provenance_ref": "<private verified manifest/SBOM/supply-chain evidence>",
  "rollback_evidence_ref": "<private exact image pair migrated-schema qualification>",
  "restore_evidence_ref": "<private isolated restore drill>"
}
```

The shape checker is not signature verification, spend enforcement, authentic evidence, or deployment permission. The maintainer independently checks all evidence and budget controls. The operator runs only the approved manual workflow from main with target=staging and exact candidate/prior digests and full SHA, ticket, plan hash and packet hash. The current workflow supports the configured us-central1 region; another region requires separately reviewed change. Plan and packet, raw service config and provider output are never public workflow artifacts or printed. Before mutation the workflow checks the prior full traffic revision, resolved digest, configured SHA and HTTP health; the saved plan must be a no-change current baseline. Terraform stale-plan detection may halt; any changed scope requires new approval. Candidate migration applies before image roll. Failed migrations/rolls halt and require manual reconciliation, never automatic rollback or blind re-execution.

## Actual readback and stop gates after an authorized attempt

The maintainer obtains restricted provider operation IDs and logs (Cloud Run migration execution result, candidate serving revision and resolved digest, /health/ready + release SHA, all 20 checksum ledger rows, app role effective ACL/RLS, migration/backup/restore timing and before/after fingerprints). Do not infer from successful request or smoke only. Use synthetic verified Principal→Actor→Runtime→Data from the real staging realm, append/readback, deny wrong issuer/audience/azp/expired, revoked identity/actor, cross-tenant/header/role spoofing, IdP and data outage/no fallback, key rollover; document logout/revocation semantics. Forge audit-only 409/no execution and no real dispatch. Record reviewer/time/environment/artifact and actual outcome in restricted evidence; no receipt equals execution claim. Do not proceed if evidence, budget, rollback, environment isolation or human signatures are absent or mismatched. [AIO-133](https://linear.app/aion-empire/issue/AIO-133) structural bundle is not approval.

**Current state:** disposable CI and source/package proof only. No release artifact publication, persistent staging approval/plan, private storage, authorized target, exact-image rollback/restore proof, credentials, deployment, or live migrations established by this draft.
