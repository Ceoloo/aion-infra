# VPS deployment profile

**A minimal, low-cost deployment of AION on a generic Ubuntu/Linux VPS**
(Hostinger, DigitalOcean, Hetzner, an EC2 VM, or any Ubuntu server). It uses no
Hostinger-specific APIs. It satisfies the same
[deployment contract](../../contracts/deployment-contract.md) as AWS and GCP,
running the **same runtime image** and the **same aion-data migrations**.

## OPS-001 topology (canonical)

```
DNS ──▶ runtime.<domain>          production: runtime.srv1655818.hstgr.cloud
          │
          ▼
       Traefik :443               (host edge — already on this VPS)
          │
          ▼
    aion-runtime :8080            (Docker; NOT published on the host)
          │
          ▼
       PostgreSQL                 (Mode A local or Mode B managed — never public)
```

Production uses the free Hostinger machine FQDN (`runtime.srv1655818.hstgr.cloud`) by owner decision
(2026-09-25; AION owns no domain). That name is bound to the server, so moving or recovering
the Runtime changes its URL — follow "Runtime hostname change" in `docs/recovery-kit.md`.
A domain AION owns would remove that step.

**Do not run Caddy next to Traefik.** One edge layer only. Legacy Caddy remains
available as compose profile `caddy` for greenfield hosts without Traefik.

### Two host-Traefik topologies

| Host Traefik runs… | `AION_TRAEFIK_NETWORK_EXTERNAL` | `AION_TRAEFIK_NETWORK` | Who owns the network |
|---|---|---|---|
| on its own Docker network (DO/Hetzner-style) | `true` | that existing network's name | the host Traefik; deploy only attaches, and fails if absent |
| `network_mode: host` (the Hostinger box) | `false` | `aion_edge` (any name) | **AION** — `scripts/deploy.sh` creates the bridge if missing; a host-network Traefik still routes to the container's IP on it |

The Runtime never publishes `:8080`. Traefik reaches it over this network by the
`traefik.docker.network` label; nothing else on the host can.

Then:

```
Vercel Operator Console (server-side BFF proxy)
  └─ RUNTIME_URL=https://runtime.srv1655818.hstgr.cloud
```

`VITE_AION_TENANT_ID` / `VITE_AION_OPERATOR_ID` are **frontend hints only**.
Tenant isolation and actor authorization are enforced by the Execution Gateway
(`x-aion-tenant-id` + Core policy) — never by Vite env vars.

## Layout

```
providers/vps/
├── README.md
├── docker-compose.yml     aion-runtime (+ Traefik labels) + optional postgres
├── .env.example           secrets contract (copy to root-owned 0600 /opt/aion/.env)
├── .env.monitor.example   aion-monitor config (thresholds + alert webhook)
├── .env.backup.example    aion-backup config (S3-compatible creds)
├── twenty/                CRM-001 Twenty SoE overlay (profile twenty — OFF by default)
│   ├── README.md
│   └── docker-compose.twenty.yml
├── traefik/
│   └── aion-runtime.yml.example   optional file-provider snippet
├── legacy/
│   └── Caddyfile          only with AION_EDGE=caddy (no Traefik on host)
├── system/
│   ├── init-roles.sh
│   ├── aion-monitor.service / .timer   runtime failure detection (60s)
│   └── aion-backup.service / .timer    off-host encrypted backup (daily)
└── scripts/
    ├── bootstrap-server.sh
    ├── deploy.sh                    pull → validate-env → migrate → roll → readiness → smoke
    ├── validate-env.sh              preflight: required + JSON-shaped .env vars
    ├── monitor-runtime.sh           failure detection (container + external health)
    ├── report-stale-approvals.sh    read-only: aged pending/awaiting_approval rows
    ├── report-unclassified-missions.sh  read-only: missions awaiting KPI classification (needs the reconciliation SQL)
    ├── backup.sh
    └── restore.sh
```

### Twenty CRM overlay (CRM-001)

Optional self-hosted Twenty on `aion_internal` (separate Postgres volume). See
[`twenty/README.md`](twenty/README.md). **Do not enable in production or set
`CRM_PROVIDER=twenty` on Runtime until workflow / isolation / governance /
rollback proofs pass.** Default deploy path remains GHL-only.

## Database modes (same application, config-only difference)

**Mode A — local PostgreSQL** (cheapest, simplest):

```bash
AION_LOCAL_DB=1 ./scripts/deploy.sh
```

**Mode B — managed PostgreSQL** (lower operational risk):

```bash
./scripts/deploy.sh
```

## Secrets

- root-owned, `0600` `/opt/aion/.env` (from `.env.example`, never committed);
- separate `DATABASE_URL` (app) vs `MIGRATION_DATABASE_URL` (migrate one-shot only);
- immutable, **digest-pinned** `AION_IMAGE=ghcr.io/ceoloo/aion-runtime@sha256:<digest>`
  (deploy-vps.yml resolves the release tag to a digest and writes it);
- `AION_CORS_ORIGINS` = approved Vercel Console origins (comma-separated);
  enforced by the Traefik `aion-cors` middleware, not the Runtime.
  Methods must include `GET,POST,PATCH,OPTIONS` (PATCH = mission close).
- **ADR-005 auth (Track A):** `AION_AUTH_MODE=required` and
  `AION_GATEWAY_API_KEYS` (JSON array of token→principal) must be set in
  `/opt/aion/.env` only — compose injects them into `aion-runtime`. Without
  them, Runtime tip with identity plane fails startup or rejects product
  callers. For Revenue Copilot, also set `AION_RUNTIME_API_KEY` to a
  **service** principal token that appears in `AION_GATEWAY_API_KEYS`
  (`kind=service`, roles include `invoke`, `tenantIds` includes
  `aion-systems`). Operator Console / ops need a separate **operator**
  principal with `approve` + `invoke`. Never commit real tokens.

## Deploy (OPS-001 checklist)

1. Provision `/opt/aion/.env` with production values (`AION_ENVIRONMENT=production`,
   DB URLs, `AION_IMAGE=ghcr.io/ceoloo/aion-runtime@sha256:<digest>` — a
   digest-pinned, boot-certified release image, never a tag, `:latest`, or
   `main`; `deploy-vps.yml` fills this in. **Track A:** pin a Runtime tip from
   `main` at/after identity+durability (ADR-005), not only
   `execution-platform-v0.2.2`. `AION_DOMAIN=runtime.srv1655818.hstgr.cloud` (production),
   Traefik entrypoint / cert resolver matching the host). Set
   `AION_AUTH_MODE=required` and a real `AION_GATEWAY_API_KEYS` JSON array
   (placeholders in `.env.example`).
2. Set the Traefik network vars for your topology (see the table above):
   `AION_TRAEFIK_NETWORK_EXTERNAL` + `AION_TRAEFIK_NETWORK`. For a
   `network_mode: host` Traefik, `deploy.sh` creates the bridge — no manual
   `docker network create` needed.
3. Runtime stays on the internal + edge networks — **do not** publish `:8080`.
4. Make sure `AION_DOMAIN` resolves to the VPS (the Hostinger FQDN does automatically; a custom domain needs an `A`/`AAAA` record).
5. `cd /opt/aion && ./scripts/deploy.sh` (or GitHub `deploy-vps.yml`).
6. Verify (non-destructive; preferred overnight / P0 gate):
   ```bash
   URL=https://runtime.srv1655818.hstgr.cloud \
     CHECK_SERVICES=1 \
     CORS_ORIGIN=https://aion-operator-console.vercel.app \
     ../../scripts/verify-p0-runtime-readiness.sh
   ```
   Or manually: `/health/live`, `/health/ready`, `/` release JSON, one
   tenant-scoped `/v1/...` path (expects `x-aion-tenant-id`). Full checklist:
   [docs/p0-overnight-readiness.md](../../docs/p0-overnight-readiness.md).
7. Configure GitHub Environment secrets: `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`.
8. **Only then** create the Vercel `aion-operator-console` project with
   `RUNTIME_URL=https://runtime.srv1655818.hstgr.cloud` (server-side BFF proxy target), set `AION_CORS_ORIGINS`
   to that Vercel origin, and recreate the Runtime container so Traefik picks up
   the `aion-cors` middleware. Preflight check (include PATCH — mission close):
   `curl -i -X OPTIONS https://runtime…/v1/missions -H 'Origin: <vercel origin>' -H 'Access-Control-Request-Method: PATCH' -H 'Access-Control-Request-Headers: content-type,authorization'`
   → `200`/`204` + `Access-Control-Allow-Origin: <vercel origin>` + methods include `PATCH`.
   **Do not AI-auto-deploy production** — human reviewers only.

### Sync compose labels before image roll

`deploy-vps.yml` only updates `AION_IMAGE` / `GIT_SHA` and re-rolls the
container. It does **not** pull `docker-compose.yml` from git. After merging a
Traefik label or Runtime env allowlist change (CORS methods, `AION_AUTH_MODE`,
`AION_GATEWAY_API_KEYS`), copy the updated compose onto the host and ensure
`/opt/aion/.env` has the new secrets **before** the next roll:

```bash
# on a machine with SSH to the VPS (as root or with write to /opt/aion)
scp providers/vps/docker-compose.yml root@<vps>:/opt/aion/docker-compose.yml
# edit /opt/aion/.env (0600 root:root) — set AION_GATEWAY_API_KEYS + Copilot key
# then approve / re-run deploy-vps (or: cd /opt/aion && sudo ./scripts/deploy.sh)
```

CI drives deploys over SSH — see
[`.github/workflows/deploy-vps.yml`](../../.github/workflows/deploy-vps.yml).

## Backups (Mode A)

`scripts/backup.sh` / `scripts/restore.sh` — encrypted off-host dump; restore
into an isolated target. Mode B uses the managed provider's PITR. Not active
by default (no storage credentials exist until provisioned) — see
[docs/runbook.md](../../docs/runbook.md) "Enable off-host backups".

## Runtime failure detection

`scripts/monitor-runtime.sh` + `system/aion-monitor.{service,timer}` — a
60s host-level timer that checks `aion-runtime` container state and the
external `/health/ready` endpoint, independent of the runtime being up.
Built after the 2026-09-14 outage where the container crash-looped for ~6
days with no alert. See [docs/runbook.md](../../docs/runbook.md) "Runtime
failure detection" and [docs/observability.md](../../docs/observability.md).

## Hardening

`scripts/bootstrap-server.sh` — Docker, ufw 22/80/443, `/opt/aion`, deploy user.
It does **not** install Traefik; on Hostinger the edge is already present.
Wire the Runtime to it via `AION_TRAEFIK_NETWORK` / `AION_TRAEFIK_NETWORK_EXTERNAL`
(see the topology table above).

## Deploy safety

- **Digest-pinned identity (no verify→deploy TOCTOU):** `deploy-vps.yml` (blank
  `runtime_image`) resolves the newest `execution-platform-vX.Y.Z` tag,
  dereferences the annotated Git tag to its commit SHA, `GET`s the GHCR manifest,
  captures the authoritative `Docker-Content-Digest`, and deploys
  `ghcr.io/ceoloo/aion-runtime@sha256:<digest>` — the verified artifact *is* the
  pull reference. `runtime_image` pins are canonicalised the same way (any tag →
  its digest); a non-`execution-platform-vX.Y.Z` pin also needs the `git_sha`
  input. It never deploys a mutable tag, `:latest`, or `aion-runtime`'s `main`.
- **Fail-closed migrations:** a failed migration aborts before the runtime is
  rolled; the previous container keeps serving.
- **Compatibility-gated rollback:** migrations are forward-only. If the new
  container fails readiness or smoke, `deploy.sh` restores the previous image
  only for the exact tested transition: `AION_ROLLBACK_COMPATIBLE_IMAGE` and
  `AION_ROLLBACK_COMPATIBLE_GIT_SHA` must identify the previously serving image
  and full commit, and `AION_ROLLBACK_TESTED_CANDIDATE_IMAGE` must identify the
  candidate digest whose migrations ran. Leave all three fields unset until
  this transition is qualified using an isolated copy of the schema. A prior
  qualification does not carry over to a different candidate image. Missing or
  mismatched values leave the candidate state in place; the script
  exits non-zero, and requires manual intervention; it does not claim that
  restoring an old container reverses schema changes.
- **Keep the previous image:** any `docker image prune -a` / `--filter until=…`
  job on the host must exclude `ghcr.io/ceoloo/aion-runtime`, or a rollback has
  nothing to roll back to.
- **Least-privilege deploy path:** CI connects with a dedicated key as the
  non-root `aion` user, whose *only* root capability is
  `sudo -n /opt/aion/scripts/deploy.sh` (`/etc/sudoers.d/aion-deploy`, with
  `env_keep` for `DEPLOY_IMAGE` / `DEPLOY_GIT_SHA` / `DEPLOY_RELEASE_TAG` only).
  `/opt/aion` is root-owned; the `0600 root:root` `.env` is written by
  `deploy.sh` itself (running as root) from those env vars — the deploy user is
  granted no `sudo sed` and cannot read `.env`.
- **Environment ⇒ ref guard:** the workflow refuses a `production` run from any
  ref but `main`, on top of the GitHub `production` Environment's own main-only
  branch policy + required-reviewer gate.

## Status

**ACTIVE / LOW-COST DEPLOYMENT PROFILE — Traefik edge (OPS-001).** Runtime image,
migrations, health endpoints, and config surface are identical to AWS/GCP.
Live VPS activation is the OPS-001 operational milestone (see aion-docs
`roadmap/ops-001-live-runtime.md`).
