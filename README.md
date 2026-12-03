# Bearings

Bearings is a self-hosted platform for infrastructure inventory, vulnerability
review and remediation. Small and large organizations can use it internally.
National CERTs and CSIRTs can offer it as a scoped service to their constituents,
including to support vulnerability coordination and follow-up where these form
part of their NIS2-related responsibilities. CIRCL operates the Luxembourg
reference deployment.

**Current pilot release: [0.1.0 RC 4](https://github.com/rommelfs/bearings/releases/tag/v0.1.0-rc.4).** The bundled lab uses synthetic data. This is a public open-source project licensed under [GNU AGPL v3.0 or later](LICENSE) (`AGPL-3.0-or-later`).

The [national workspace](docs/user-guide/circl-overview.md) gives authorized
analysts a cross-organization view of reported inventory, current issues and
review activity. Companies can work within their own organization workspace.
An instance's inventory and workflows support the operator's processes;
compliance, regulatory reporting and national coverage require separate
assessment.

## Documentation and project introduction

Start with the [documentation index](docs/README.md), [FAQ](docs/faq.md) and [current next steps](docs/product/next-priorities.md). The four-language [public static website source](website/README.md) explains the product with use cases and synthetic screenshots. [Company invitations and merges](docs/user-guide/company-members.md) and [personal customer MISP access](docs/user-guide/personal-misp.md) are implemented with explicit local/native permission boundaries.

To preview the website locally and open it in your browser: `python3 scripts/dev.py website --language de` (EN/FR/LB are also available). The preview uses HTTP on `127.0.0.1:8050`; the application keeps its separate HTTPS entrance.

For a self-hosted instance, start with the
[deployment guide](docs/operations/deployment.md). For a local evaluation with
synthetic data, follow the [quick start](docs/releases/0.1.0-rc.4.md#try-the-bundled-lab).

## Features and implementation

The [current release notes](docs/releases/0.1.0-rc.4.md) cover installation,
upgrades, validation and known limits. See the [implementation guide](docs/features.md)
for platform coverage, evidence rules and source entry points.

| Area | Implemented |
| --- | --- |
| **Linux inventory client** | Server-hosted Go client and installer, OS and dpkg/RPM inventory, configured application version probes, systemd reporting, signed client updates and removal. Compatible deployments send compact 15-minute checks when inventory is unchanged. [Install and roll out](docs/integrations/linux-rollout.md) |
| **Windows inventory client** | Standalone x64, ARM64 and x86 EXEs, setup window, scheduled reports, OS build and machine-wide installed software, read-only Windows Update cache and restart evidence, signed client updates and removal. [Install and update](clients/windows/README.md) |
| **macOS inventory client** | Self-contained Apple Silicon and Intel apps, launchd reporting, OS build, system-wide app bundles, installer receipts, Homebrew formulae with reported tap provenance, Apple and Homebrew update checks, signed client updates and removal. [Install and update](docs/integrations/macos-agent.md) |
| **Infrastructure and inventory** | Machine-first attention overview, complete host software CSV export, filters for device-reported updates and public catalog versions, and tenant-scoped NetBox synchronization. A shared product catalog supports reusable release and CVE mappings. [Infrastructure overview](docs/user-guide/infrastructure-overview.md) · [Software coverage](docs/user-guide/software-coverage.md) · [NetBox](docs/integrations/netbox.md) |
| **Vulnerability review** | Views by CVE, machine or software, with filters for CVSS, Ubuntu priority and assessment. Supported distribution, Windows, Apple and application version rules distinguish current findings, cleared versions and evidence gaps. Vendor fixes, local update availability and analyst decisions are shown as separate evidence. [Continuous review](docs/user-guide/continuous-review.md) · [Implementation and supported evidence](docs/features.md#vulnerability-and-update-evidence) |
| **Personal MISP intelligence** | Permission-scoped event caching with a configurable time window. Retries use smaller pages and resume bounded refreshes. The interface shows the last complete window. [Personal MISP](docs/user-guide/personal-misp.md) |
| **Remediation and coordination** | Private FlowIntel plans by CVE or machine with grouped fixes, reviewed mitigations, recipient approval and progress tracking. Scoped notifications, optional RT/RTIR and reviewed MOSP/MONARC risk scenarios. [FlowIntel](docs/user-guide/flowintel.md) · [Notifications](docs/user-guide/notifications.md) · [Risk scenarios](docs/user-guide/risk-scenarios.md) |
| **Company and national workspaces** | Separate navigation and permissions, scoped national overview and map, registrations and membership, emergency contact checks, review reminders and optional Keycloak SSO and company federation. [National overview](docs/user-guide/circl-overview.md) · [Company guide](docs/user-guide/companies.md) · [SSO](docs/operations/sso.md) · [Federation](docs/integrations/federation.md) |

**Coverage limits.** Version evidence depends on the recorded installation and
supported vendor rules. Unknown or stale evidence remains visible; a current
match can still require a configuration or exposure review. See
[release validation and limits](docs/releases/0.1.0-rc.4.md#validation-and-limits)
and the [backlog](docs/backlog.md).

See [asset location, source-severity filters and linked analyst triage](docs/user-guide/asset-triage.md).

[CIRCL company map](docs/user-guide/circl-map.md): severity markers and optional heatmap, local Luxembourg postal/place lookup, explicit manual points and current scoped problem links; no external tiles or address submission.

[Self-registration and data-review reminders](docs/user-guide/reporting-registration.md): email confirmation immediately opens a private company workspace; CIRCL sharing is approved afterward. Registration includes an emergency telephone and explicit sharing/update/periodic-check commitments. Platform admins and CIRCL for shared organizations manage the review intervals; required service email checks and owner confirmations keep networks/domains and optional software inventory current. An optional independently confirmed team notification mailbox keeps shared security/NOC contacts separate from personal logins. Platform admins can inspect local lab mail, retry verification and use an audited private-access activation override with owner password setup; mailbox proof and CIRCL sharing stay separate.

[Company configuration & setup](docs/user-guide/company-configuration.md): after CIRCL approval, a resumable four-part guide covers IPs/networks/domains, local hardware/software entry, manual AIL keyword/Honeytoken configuration and contacts/public communication material. Sections also work independently, with autosave, conflict protection and a setup progress bar. Registration accepts optional public PGP/S/MIME material instead of requiring infrastructure declarations. AIL configuration is exported for manual import and human review; no direct connector or automatic alerts.

New to Bearings? Open **Start here** for a [guided case](docs/user-guide/guided-cases.md): machine → evidence → risk → action → follow-up. The opt-in PHP example uses CVE-2026-109618 and CVE-2026-109619; product/CVE selection stays flexible.

[Choose MOSP/MONARC risk scenarios](docs/user-guide/risk-scenarios.md) by name with integrated search and preview; no manual UUID entry is needed.

See the [unpatched Exchange example and analyst workflow](docs/user-guide/exchange-example.md) for CVE-2026-70571, possible consequences, in-app review cues and notification limits.

## Explore synthetic scenarios

The bundled lab now includes **10 fictional companies, 300 assets, 900 installations, 960 asset issues, six weeks of exposure history and offline response/message previews**. Follow **Explore the scenarios** in the banner. Its fictional firms now include clearly synthetic addresses across Luxembourg for the local company map; edited/real addresses remain untouched. No scans, messages or remote cases are created by this dataset. Platform administrators can preview and safely remove the tracked examples; a retained marker prevents reseeding on restart. See [synthetic data, cleanup and production boundaries](docs/operations/synthetic-data.md).

## Optional single sign-on

Start the complete bundled lab with shared sign-in:

```sh
python3 scripts/dev.py up --sso --flowintel --rtir
python3 scripts/dev.py trust
python3 scripts/dev.py credentials
python3 scripts/dev.py sso-smoke
```

Import the exported public CA into your browser/OS. **Bearings + NetBox + FlowIntel + RT** use the same retained Keycloak lab with distinct clients and explicitly bound identities. As `circl-analyst`, sign in once and use each application's SSO button; `company-admin` has Bearings/NetBox access and is intentionally denied in the CIRCL FlowIntel workspace. Local roles and emergency password accounts remain independent. The starter provisions the FlowIntel and RT clients automatically, including in retained realms. RT supplies separate company/CIRCL queues, scoped API tokens and local-only mail; [RT lab guide](docs/operations/rt-lab.md). All options are remembered for the next `up`. Allow about 10 GB of Docker memory for all optional services.

For an existing **RT/RTIR 5.x** installation, `python3 scripts/dev.py rt-sso --help` generates a private Apache/OIDC and RT account-mapping bundle; [installation](docs/operations/rt-sso.md) belongs on its authentication/RT execution boundary. The optional RT reference uses `--rt`; `--rtir` adds native **RTIR 5.0.10** Incidents and linked Investigations with CIRCL-only access. See the [RTIR lab and analyst workflow](docs/operations/rtir-lab.md). See [SSO setup, permissions and sign-out behavior](docs/operations/sso.md).

## Start with bundled NetBox (recommended)

Requires Docker Engine/Desktop with Compose v2.24+ and Python 3.10+ on the host. Application dependencies run in containers; no local uv/PostgreSQL/NetBox installation is needed. Allow about 6 GB of Docker memory and 10 GB of disk space. Images support AMD64 and ARM64, including Apple Silicon. First startup can take several minutes while NetBox migrates its database.

On macOS, install Docker Desktop (`brew install --cask docker`), launch it (`open -a Docker`), complete its first-run setup and wait for the engine to run. Verify `docker info` and `docker compose version` in your terminal. If the app is already installed but `docker` is missing, check Docker Desktop’s CLI/PATH settings.

From your checkout:

```sh
python3 scripts/dev.py up
python3 scripts/dev.py credentials
```

Bearings runs on loopback port **8000**, bundled NetBox on **8443 (HTTPS)**. The credentials command displays the generated **local-development** password: use `company-admin`, `circl-analyst`, or `platform-admin` in Bearings, and `netbox-admin` in NetBox. Existing passwords are not reset. Databases, secrets and demo inventory persist across restarts.

The lab includes two tenant-scoped NetBox connections: read/write and read-only, with synthetic devices, VMs, IPs, prefixes and local software installations. A background worker processes portal submissions automatically. These are real NetBox API connections to synthetic local data, separate from the existing fixture-only Example Labs workspace. NetBox cookies use distinct names so both applications can stay logged in.

Bearings automatically trusts the generated local NetBox CA. To use the NetBox browser interface, export its **public** CA with `python3 scripts/dev.py trust` and trust that certificate locally in your browser/OS. Private CA keys are not exported and verification is never disabled. See the [development stack guide](docs/operations/development-stack.md).

```sh
python3 scripts/dev.py query        # live GET queries and connection health
python3 scripts/dev.py smoke        # bundled-only synthetic writes and retry checks
python3 scripts/dev.py down         # stop containers; retain all data
```

### Use an existing NetBox instead

Replace the example URL and tenant ID with your approved instance. The API token is prompted without echo and stored outside Git.

```sh
python3 scripts/dev.py configure --url https://netbox.example.org --tenant-id 42
python3 scripts/dev.py up --external
```

External mode is **read-only by default** and starts no bundled NetBox, Redis/Valkey or NetBox database services. For a dedicated organization-owned instance, explicitly use `--dedicated` instead of a tenant ID. Options cover legacy authentication, private destinations, custom CA certificates, HTTPS ports and explicit read/write capability. Switching modes stops the previous lab and retains its volumes; each external endpoint/scope/access mode gets a separate development database. Initialization never provisions external NetBox; the worker processes authorized pending submissions only for read/write connections.

The worker imports all four supported NetBox object types every 15 minutes by default, for bundled and external connections. Use **Refresh inventory** in the organization workspace to queue an earlier import. Operator administration can pause imports or change the interval. Missing objects remain available for review; local software, criticality and findings are retained. [Configuration and lifecycle details](docs/operations/development-stack.md).

## Run Bearings directly (without bundled NetBox)

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/), and optionally Docker for PostgreSQL. Run these commands from your existing checkout directory, the one containing `manage.py`. No `/workspace` path is needed on your own machine.

```sh
uv sync --frozen
export DJANGO_DEBUG=1
# Use a random DJANGO_SECRET_KEY for anything beyond an isolated local session.
uv run python manage.py migrate
# Enter a password of at least 12 characters when prompted (input is hidden).
# Start the server only if seeding succeeds.
uv run python manage.py seed_demo && uv run python manage.py runserver 127.0.0.1:8000
```

`seed_demo` asks for a password (12+ characters) and creates `company-admin` and `circl-analyst` only if absent. Existing passwords and operator policies are preserved. All seeded data is synthetic, including the evidence record. `--no-users` is available for noninteractive checks. Create a separate platform administrator with `uv run python manage.py createsuperuser`; demo users have no platform administration privileges.

Sign in as `company-admin` for the organization view or `circl-analyst` for the CIRCL view, using the password you entered during seeding.

If seeding reports `CommandError: Use at least 12 characters`, the transaction rolls back and no demo accounts are created by that attempt. Rerun `uv run python manage.py seed_demo` with a longer password before starting the server. If accounts already exist from an earlier successful run, seeding leaves their passwords unchanged; reset a forgotten password with `uv run python manage.py changepassword company-admin` (or `circl-analyst`). Do not delete the database to fix a login problem.

Use the existing checkout. Cloud tasks already run in isolation; do not create worktrees unless explicitly requested. No live process is assumed to survive a restored cloud snapshot.

Run durable inventory writes and prepare reminders in a separate shell:

```sh
export DJANGO_DEBUG=1
uv run python manage.py process_jobs
uv run python manage.py remind_contacts
```

Commands run once. For local continuous processing, run `while uv run python manage.py process_jobs; do sleep 10; done`. SQLite supports one worker only. Reminders and verification messages are written under `.local/mail/`; they are **never sent to real companies**. Tokens are submitted on the contact verification page. The message does not establish authority or emergency availability.

### Multiple NetBox instances

Platform administrators register each NetBox instance under `/admin/` with its HTTPS endpoint, token environment-variable **name**, authentication scheme, and read-only (default) or read-write capability. Bind each organization to its authoritative instance. Shared instances require tenant-scoped bindings; querying a whole instance requires an explicit dedicated-organization assignment. Use a least-privilege key for each instance. No credentials are stored in the database.

```sh
# After operator configuration and secure credential injection:
uv run python manage.py query_netbox --all
uv run python manage.py query_netbox --source "<binding-uuid>" --object-type devices --object-type virtual-machines
# Also supported: --object-type ip-addresses and --object-type prefixes
```

This is a GET-only query runner for both connection modes. It reports counts and per-binding query health, never raw records or keys. It deliberately does not import results; use `sync_netbox` for a complete inventory refresh. Queries paginate within the approved endpoint/scope and fail closed on partial/ambiguous results. Read-only instances reject portal asset submission and queued external writes; local software records remain editable according to membership. See [NetBox setup and migration](docs/integrations/netbox.md).

For PostgreSQL, use `docker compose up -d db`, export `DATABASE_URL=postgresql://bearings:local-development-only@127.0.0.1:5432/bearings`, then rerun migrations. The Compose password is intentionally local-only. `docker compose up --build` additionally runs the local web application. See [deployment](docs/operations/deployment.md).

## Verify

```sh
DJANGO_DEBUG=1 uv run python manage.py check
DJANGO_DEBUG=1 uv run python manage.py makemigrations --check --dry-run
DJANGO_DEBUG=1 uv run python manage.py test
uv run ruff check .
uv run ruff format --check .
```

Tests use isolated databases and synthetic service responses. For PostgreSQL, run the same commands with `DATABASE_URL` set; a test database creation privilege is needed. CI runs both database backends. `/api/v1/organizations/<slug>/inventory/`, `/findings/`, and `/findings/<id>/evidence/` require a login session. These APIs are read-only. All HTML writes use CSRF protection.

Live vulnerability retrieval is opt-in through the inventory UI: select an installation and a CVE ID. The adapter fetches the CVE JSON 5 record from Vulnerability-Lookup and persists a review relationship. It **does not claim the product is affected**. Network access to `vulnerability.circl.lu` is required; live retrieval was validated in this instance. Cloud proxy-only DNS additionally needs `CONNECTOR_PROXY_DNS=1` (see the integration document). No key is required for this public read. The demo finding uses `fixture://...`, never a fabricated live response.

## Connected application workspace

With `up --sso --flowintel --rtir`, open **https://localhost:9441/applications/** after trusting the public lab CA. NetBox, FlowIntel and RT/RTIR can run inside Bearings navigation. Sign into each native app in its separate SSO tab once, return and select **Show in workspace**; existing IdP sessions avoid another password prompt. Native roles/sessions remain independent; company accounts do not gain CIRCL case access. External destinations need explicit operator embedding approval or use their separate-tab view. See [setup, browser policies and screenshots](docs/user-guide/applications.md).

## Documentation

- [Architecture](docs/architecture.md), [data model](docs/data-model.md), [authorization](docs/authorization.md), [correlation](docs/correlation.md)
- [NetBox](docs/integrations/netbox.md), [Vulnerability-Lookup](docs/integrations/vulnerability-lookup.md), [MISP](docs/integrations/misp.md), [Plum Island](docs/integrations/plum-island.md)
- [Workspace navigation and visual review](docs/reviews/workspace-ux.md) · [Notification workflow](docs/user-guide/notifications.md) · [Synthetic asset triage](docs/user-guide/asset-triage.md)
- [FlowIntel setup and workflow](docs/user-guide/flowintel.md) · [integration design](docs/integrations/flowintel.md)
- [Company guide](docs/user-guide/companies.md), [CIRCL guide](docs/user-guide/circl.md)
- [Development stack](docs/operations/development-stack.md), [deployment](docs/operations/deployment.md), [backup/restore](docs/operations/backup-restore.md), [synchronization](docs/operations/synchronization.md), [incident handling](docs/operations/incidents.md)
- [Licensing](docs/licensing.md), [public-license decision](docs/decisions/0002-license-and-public-development.md)
- [ADR](docs/decisions/0001-modular-monolith.md), [open decisions](docs/decisions/open.md), [backlog](docs/backlog.md), [validation record](docs/validation.md)
- [Contributing](CONTRIBUTING.md), [security](SECURITY.md), [agent instructions](AGENTS.md)

## Inventory import and refresh

The Docker starter runs periodic imports automatically. For an immediate complete refresh:

```sh
python3 scripts/dev.py manage sync_netbox --all
```

Native development uses `DJANGO_DEBUG=1 uv run python manage.py sync_netbox --all`; schedule `sync_netbox --all --due` alongside `process_jobs` when running without the starter worker. A refresh performs GETs only for both read-only and read/write connections. Each source commits only after all four object types/pages validate; failures retain its last complete projection and success time while other sources continue. Missing objects are flagged for review rather than deleted. See [synchronization](docs/operations/synchronization.md) for field ownership, scheduling, freshness and limits. The inventory API now returns up to 100 assets per page (`?page=2`) with pagination metadata.


Native CIRCL operators can enable [managed NetBox host registration with VM technology tags](docs/operations/managed-netbox.md) after the read-only pilot. The staged command verifies both the external object and Bearings import while preserving existing client keys and software/CVE records. Existing rollout codes retain their original mode.

Managed Linux inventory can export native interfaces/IP assignments to an explicitly configured tenant VRF and a structured OS/software/provenance snapshot to central or customer-owned NetBox. Per-customer RW setup and the separately planned NetBox-to-NetBox migration are described in [managed NetBox operations](docs/operations/managed-netbox.md#reported-inventory-export-migration-0064).

The [21 November UI/security audit](docs/audits/2026-11-21-ui-security.md) records production read-only observations, synthetic authenticated checks, scoped UI corrections, frozen dependency security updates and remaining infrastructure/audit work.
