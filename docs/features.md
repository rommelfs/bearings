# Features and implementation

Bearings connects inventory, vulnerability evidence and remediation in the
company and national workspaces. Companies can run Bearings for their own
inventory and remediation. National CERTs and CSIRTs can operate it as a
constituent service with organization-level sharing controls. CIRCL operates
the Luxembourg reference deployment. This page describes the shipped release
candidate. See the [quick start and installation instructions](releases/0.1.0-rc.4.md)
and [validation record](validation.md).

## Inventory clients

| Platform | Collection | Enrollment, reporting and updates |
| --- | --- | --- |
| Linux | OS and kernel, dpkg/RPM packages, and configured application version probes. | Server-hosted installer, organization rollout key, systemd service and signed self-updates when enabled. Compatible receivers and clients use signed compact checks for unchanged inventory. [Rollout](integrations/linux-rollout.md) · [Client updates](operations/linux-client-updates.md) |
| Windows | Build and revision, machine-wide uninstall registrations, local Windows Update cache and restart indicator. | Server-built standalone Go executable for x64, ARM64 or x86. The setup window enrolls and configures Task Scheduler under the reporting account. Publisher-key builds verify signed client updates. Older installations can require a one-time update to the publisher-key build. [Client setup](../clients/windows/README.md) · [Client updates](operations/windows-client-updates.md) |
| macOS | OS version and build, system-wide app bundles, installer receipts, Homebrew formulae with recorded tap provenance, read-only Apple and Homebrew update checks. | Server-hosted self-contained app for Apple Silicon or Intel. The setup window enrolls and configures launchd. Signed update manifests authenticate app updates; deployed Developer ID builds use the configured signing station. [Client setup, updates and signing](integrations/macos-agent.md) |

The organization administrator creates a bounded, expiring rollout key.
Each client generates its own device identity. The server verifies signed
reports, queues them for processing and records whether inventory was applied.
Per-device status and retained observations let administrators distinguish an
unreachable client, incomplete collection and unchanged inventory. Platform
guides cover local uninstall and administrator-requested retirement, including
the next-contact requirement for remote cleanup.

## Vulnerability and update evidence

| Evidence | Implemented coverage |
| --- | --- |
| Linux distribution advisories | Version comparisons for supported Ubuntu, Debian and Red Hat releases using native package versions and vendor rules. The UI distinguishes a vendor-listed fix, a fix channel and host repository availability. [Distribution coverage and limits](integrations/distro-cves.md) |
| Windows | Curated application and Microsoft servicing evidence. The host's read-only update cache can report pending or installed update identities and a restart indicator. Supported build and servicing rules are bounded by product identity and available evidence. [Windows CVE rules](integrations/windows-cves.md) · [Windows inventory contract](integrations/windows-agent.md) |
| macOS | Same-branch version comparisons where Apple CNA advisories provide a supported fixed boundary. The Apple watch queries advisories published or changed in the last 180 days and retains older evidence already collected. Apple update availability and Homebrew's local formula catalog are independent signals. Tap provenance can identify the reported source. Homebrew advisory evaluation is a follow-up. [macOS OS, Homebrew and CVE review](integrations/macos-agent.md#os-homebrew-and-cve-review) |
| Third-party applications | Explicit product watches, built-in MISP version rules and organization-configurable numeric profiles for supported structured vendor rules. The profile belongs to the product watch. A shared operator-reviewed catalog can reuse exact release and CVE identities across installations. [Continuous review](user-guide/continuous-review.md) · [Custom rules](integrations/macos-agent.md#os-homebrew-and-cve-review) |

In **Vulnerability review**, switch among CVE, machine and software views.
Use minimum CVSS, Ubuntu vendor priority, assessment and workflow filters to
narrow the scope. Use evidence details to see what was compared and whether a
fix is known. Compare the current assessment with the next report after
remediation. Version matching, host update availability and saved analyst
decisions each have their own evidence and lifecycle.

## Inventory, remediation and operations

- **Infrastructure.** Machine-first attention pages, a per-installation software
  ledger, complete host software CSV export, update filters before pagination,
  manual/CSV inventory, tenant-scoped NetBox synchronization and optional
  managed writes. Local hardware classification can be corrected without
  reenrolling the device. [Infrastructure](user-guide/infrastructure-overview.md) ·
  [Software ledger](user-guide/software-coverage.md) · [NetBox](integrations/netbox.md)
- **Personal MISP.** Configurable event windows, smaller-page retries and
  resumable refreshes keep authorized research local to the permission-scoped
  cache. [Personal MISP](user-guide/personal-misp.md)
- **Remediation.** Prepare a private FlowIntel plan by CVE across machines or
  by machine across CVEs. Review grouped fixes, mitigations, recipients and
  approvals before hand-off. [FlowIntel](user-guide/flowintel.md#plan-remediation-by-cve-or-machine)
- **Coordination.** Company and national workspaces have distinct navigation
  and scoped data. Contacts, organization review reminders, optional SMTP,
  RT/RTIR and MOSP/MONARC links support the human response workflow.
  [National overview](user-guide/circl-overview.md) ·
  [Notifications](user-guide/notifications.md) ·
  [RT/RTIR](integrations/rt-rtir.md) · [Risk scenarios](user-guide/risk-scenarios.md)
- **Deployment.** The bundled Docker development stack uses synthetic data.
  A native Ubuntu 24.04 deployment uses PostgreSQL, Django, systemd and an
  operator-configured HTTPS origin. Publishing downloads builds clients for the
  server and retains the configured trust and signing boundaries.
  [Development stack](operations/development-stack.md) · [Ubuntu server](operations/ubuntu24.md)

## Source entry points

| Concern | Source |
| --- | --- |
| Client collection and reporting | [Linux and shared Go client](../clients/linux/) · [macOS entry point](../clients/linux/main_darwin.go) · [Windows Go client](../clients/windows/) |
| Client packaging and on-server preparation | [Linux](../scripts/build_linux_client.py) · [Windows](../scripts/build_windows_client.py) · [macOS](../scripts/build_macos_client.py) · [Native ecosystem command](../deploy/ubuntu24/ecosystem.py) |
| Enrollment, validation and projection | [Rollout service](../portal/agent_fleets.py) · [Agent endpoints](../portal/agent_api.py) · [Report schemas](../portal/agent_protocol.py) · [Inventory projection](../portal/agents.py) |
| Software update evidence and catalog operations | [Shared status and filters](../portal/software_checks.py) · [Release sources](../portal/software_releases.py) · [Catalog setup](operations/software-release-sources.md) |
| CVE evaluation and shared review semantics | [Distribution evaluation](../portal/distro_evaluation.py) · [Watch evaluation](../portal/discovery.py) · [Windows](../portal/windows_cves.py) · [Apple](../portal/apple_cves.py) · [MISP](../portal/misp_cves.py) · [Customer profiles](../portal/vendor_version_profiles.py) · [Review queue](../portal/review_queue.py) |
| Remediation, authorization and national read models | [Remediation plans](../portal/remediation.py) · [FlowIntel hand-off](../portal/flowintel.py) · [Authorization](../portal/access.py) · [National snapshots](../portal/national_snapshots.py) |

See the [architecture](architecture.md) for module boundaries and the
[validation record](validation.md) for test and deployment evidence.
