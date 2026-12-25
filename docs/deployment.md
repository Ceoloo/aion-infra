# Deployment

The release pipeline and its human gates (aion-infra §24–26). Infrastructure is
declarative; releases are controlled; production is deliberate.

## Identity trust-boundary staging authorization (AIO-121)

For the Sentinel → Runtime → Data / Forge Identity rollout, **a successful PR
test must not cause a staging deployment**. Before merging this proposed
control-plane release gate, the operator must confirm whether existing
automation depends on staging auto-deploy and obtain maintainer review.
This changes the staging workflow from automatically deploying on main to
**explicit workflow_dispatch from main**, with:

- `target=staging`, `change_ticket=AIO-121`, and an exact reviewed
  digest-pinned `runtime_image=ghcr.io/ceoloo/aion-runtime@sha256:<digest>` and separate full `runtime_git_sha`. An exact approved prior digest/SHA, saved plan and private reviewed qualification packet are mandatory. See [reviewed staging release](reviewed-staging-release.md).
- Configured GitHub **staging Environment** with required reviewers. This is
  **an external administrative policy**; YAML alone does not activate human
  review. An AIO ticket string is provenance, not permission.
- Distinct staging GCP project/service account/Secret Manager secrets and
  migrations administered by the authorized maintainer.
- Previously observed serving SHA / rollback image, approved window, and
  independent reviewer/operator signatures recorded in AIO-121.

Do not dispatch on behalf of the operator without their explicit approval of
the exact project, change, image and rollback plan. Do not set protection
variables/credentials from an agent. This PR is **not** itself approval to
change staging, and it does not touch production workflows or current
runtime deployment state.

## Pipelines

The runtime **image** is built and published by the
[aion-runtime](https://github.com/Ceoloo/aion-runtime) repo (ADR-002).
aion-infra **consumes** it and builds nothing.

| Workflow | Trigger | Does |
|---|---|---|
| `validate.yml` | every PR + push to `main` | fmt, validate, tfsec (advisory), infra portability + verify, gitleaks, staging plan (if cloud auth configured) — **always runs, provider-independent** |
| `deploy-gcp.yml` (staging) | **manual dispatch on `main`** with reviewed immutable runtime image and AIO change ticket; GCP configured + staging Environment reviewers | protected review → verified prior revision → saved no-change plan → migrate exact digest → roll → verify revision digest/SHA/readiness |
| `deploy-gcp.yml` (production) | manual dispatch, `main` only **and GCP configured** | **required-reviewer approval** → same steps with prod identity |
| `deploy-vps.yml` | manual dispatch | resolve immutable image → SSH → pull → migrate → roll → readiness → smoke |

Production retains the existing `gcp-deploy` composite action. Staging uses a separate exact-digest, reviewed-plan release path; both consume the same Runtime artifact and migration entrypoint.

### Readiness gate (provider dormant until configured)

The GCP deploy jobs carry an `if` guard requiring
`vars.GCP_WORKLOAD_IDENTITY_PROVIDER` **and** the per-environment CI
service-account var to be set. Until GCP is configured the jobs are **skipped**
(not failed), so an unprovisioned provider produces no noisy red runs and a
genuine failure is unambiguous. Setting the vars makes the GCP jobs eligible. Staging additionally
requires an explicit main-branch workflow dispatch, exact candidate and prior immutable digest/full SHA, private reviewed no-change plan and qualification packet, protected Environment secret references and external required-reviewer policy; there is no automatic staging activation. `validate.yml` is **never** gated — credential-free checks run regardless.

### Immutable release (no bare `:latest`)

The existing production resolution path uses a runtime commit-SHA tag. A tag alone is not content-addressed. The reviewed staging path requires a verified manifest digest and separate full Runtime commit, with no fallback. Production's current behavior is unchanged.

Production deployments currently resolve a runtime reference
`ghcr.io/ceoloo/aion-runtime:<runtime-commit-sha>` (the `resolve` job/step reads
aion-runtime's `main` HEAD SHA, or you pin one via the `runtime_image` dispatch
input). `:latest` remains as convenience metadata but is never the deployed
reference — so rollback is deterministic and `/health`'s `git_sha` answers
"exactly which runtime is this?".

## Existing production release steps (staging uses the separate reviewed path above)

1. **Resolve immutable image** — `ghcr.io/ceoloo/aion-runtime:<sha>` (from the
   aion-runtime main HEAD, or an explicit pin). aion-infra builds no image.
2. **Apply infrastructure** — `terraform apply` (idempotent; the image is ignored
   by Terraform so this never fights the rollout).
3. **Migrate (before deploy)** — point the migration job at that image and
   `execute --wait`. A failed migration returns non-zero and **stops the deploy**
   (§18, §46, §63); the currently-serving revision stays up.
4. **Roll the service** — `gcloud run services update --image <…:sha>`; Cloud Run
   shifts traffic only after the startup probe (`/health/ready`) passes.
5. **Smoke test** — `scripts/smoke-test.sh` verifies reachability, health, and
   that the deployed SHA matches (§45).

## P0 overnight readiness (OPS-001 — verify only)

For the live Traefik → Runtime → Postgres path (and Console CORS coupling), use
the non-destructive checklist and script — **no deploy**:

- Doc: [p0-overnight-readiness.md](p0-overnight-readiness.md)
- Script: `URL=https://runtime… scripts/verify-p0-runtime-readiness.sh`

Overnight / AI agents may run that script and open PRs; they must **not**
dispatch production `deploy-vps.yml` / `deploy-gcp.yml` or SSH-roll production.

## The production human gate (§25, §64 — hard exit criterion)

Production release requires deliberate human authorization; **no AI worker
deploys production on its own**. Two independent controls:

1. **GitHub Environment protection** — the `production` environment has a
   *required reviewers* rule. The deploy job pauses until a human approves. This
   is the human gate (aion-docs/governance/human-gates.md); configure it under
   **Settings → Environments → production → Required reviewers**.
2. **Trusted ref only** — production deploys refuse any ref but `main` (§26),
   reinforced by the OIDC provider's `attribute.ref` binding to `main`
   (bootstrap module).

Production Terraform `apply` runs only inside this gated, `main`-only job, so
destructive infra changes also require the same human approval.

## Bootstrap (one-time, minimal — §10)

Remote state can't store the resources that create it, so `bootstrap` runs with a
**local backend**, by a human, once:

```bash
cd providers/gcp/terraform/environments/bootstrap
terraform init                       # local backend
terraform apply \
  -var project_id=<seed-project> \
  -var state_bucket_prefix=<globally-unique-prefix> \
  -var github_repository=Ceoloo/aion-infra
```

It creates the two state buckets, the GitHub OIDC pool/provider, and the CI
service accounts. Wire the outputs into GitHub repo **variables**
(`GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_CI_SERVICE_ACCOUNT_*`,
`GCP_TFSTATE_BUCKET_*`, `GCP_PROJECT_*`) and **secrets**
(`*_APP_DB_PASSWORD`, `*_MIGRATOR_DB_PASSWORD`). Optionally migrate the bootstrap
state into a bucket afterward.

## First environment apply

```bash
cd providers/gcp/terraform/environments/staging
terraform init -backend-config="bucket=<staging-tfstate-bucket>"
TF_VAR_app_password=... TF_VAR_migrator_password=... \
  terraform apply -var project_id=<staging-project>
```

This is a distinct human-authorized bootstrap operation, not part of the reviewed staging release workflow. The staging release requires a previously established trusted baseline; no new infrastructure can be created by its no-change release plan.

## Rollback (§47)

Because aion-data migrations are forward-only, prefer **restore previous runtime
+ forward-fix schema** over restoring the database:

- **Runtime rollback**: restoring a previous *immutable image digest* is eligible only after the exact prior/candidate transition was tested against the migrated schema. Never rerun the old migration/grants job against a newer schema. Otherwise stop and use an independently approved forward fix or restore plan.
- **Infra rollback**: revert the Terraform change and `apply`.
- **Schema**: never assume reversibility; write a forward migration. Restore the
  database only for genuine data loss/corruption
  ([backup-recovery.md](backup-recovery.md)).

## Failure behavior (§46)

| Failure | Behavior |
|---|---|
| DB unavailable at boot | runtime starts but `/health/ready` is 503; Cloud Run withholds traffic |
| Required config missing | runtime fails fast, exits non-zero, never serves |
| Migration fails | job exits non-zero; deploy halts; previous revision keeps serving |
| Deploy (service roll) fails | previous revision keeps serving; smoke fails loudly |
| Production apply partially fails | Terraform reports; re-run is idempotent; human gate already passed for the attempt |
