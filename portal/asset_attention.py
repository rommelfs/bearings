"""Presentation of update evidence and vulnerability reviews for a single asset."""

from django.conf import settings
from django.db.models import Count, F, Q
from django.db.models.functions import Upper

from .agents import current
from .distro_fix_evidence import HasVendorFix
from .review_queue import CURRENT_AFFECTED, SAVED_AFFECTED, classified
from .review_focus import machine_coverage
from .review_update_preview import asset_fix_preview
from .review_work import (
    AFFECTED_CVE,
    APPLICABILITY_TO_ASSESS,
    CONFLICTING,
    MANUAL_AFFECTED_CVE,
    MANUAL_ASSESSMENT,
    positive_package_coverage,
    verified_fix_progress,
)

MACHINE_KINDS = {"server", "vm", "desktop", "laptop", "appliance"}


def macos_update_summary(groups):
    current_groups = [group for group in groups if group["current"]]
    pending = sum(len(group["items"]) for group in current_groups)
    if pending:
        label = f"{pending} available update" + ("s" if pending != 1 else "") + " reported"
    elif current_groups:
        label = "No updates reported by checked sources"
    else:
        label = "Current update availability unknown"
    details = [
        f"{group['label']}: "
        + (str(len(group["items"])) + " available" if group["current"] else "not checked or stale")
        for group in groups
    ]
    return {"label": label, "detail": " · ".join(details), "attention": pending > 0}


def attention_for(user, asset, device, findings, windows_update, macos_updates):
    if not device and asset.kind not in MACHINE_KINDS:
        return {}
    has_package_evidence = findings.filter(distro_match__isnull=False).exists()
    has_automatic_evidence = has_package_evidence or findings.filter(discovery__isnull=False).exists()
    if has_automatic_evidence:
        findings = classified(findings, assets=[asset.pk], package_evidence=has_package_evidence)
    reviews = findings.order_by()
    affected_cve = AFFECTED_CVE if has_automatic_evidence else MANUAL_AFFECTED_CVE
    assessment = APPLICABILITY_TO_ASSESS if has_automatic_evidence else MANUAL_ASSESSMENT
    windows = bool(device and device.os.get("id") == "windows")
    counts = {
        "total": Count("pk"),
        "affected_cves": Count(Upper("record__external_id"), filter=affected_cve, distinct=True),
        "assessment": Count("pk", filter=assessment),
        "saved": Count("pk", filter=SAVED_AFFECTED),
    }
    linux_evaluable = (
        device
        and not windows
        and not macos_updates
        and settings.DISTRO_CVE_ENABLED
        and device.distro_summary.get("state") in ("ready", "partial")
        and not device.stale
        and device.distro_checked_at
        and device.distro_checked_at >= device.last_observed_at
        and current(device)
    )
    if has_automatic_evidence:
        counts["conflicts"] = Count("pk", filter=AFFECTED_CVE & CONFLICTING)
    if linux_evaluable and has_package_evidence:
        affected = Q(distro_match__component__device_id=device.pk) & CURRENT_AFFECTED
        reviews = reviews.annotate(vendor_fix=HasVendorFix(F("distro_match__vendor_fix_inputs")))
        counts.update(
            version_matches=Count("installation_id", filter=affected, distinct=True),
            fixes=Count("installation_id", filter=affected & Q(vendor_fix=True), distinct=True),
            fixed_evidence=Count("pk", filter=Q(distro_match__queue_proof__verdict="fixed")),
        )
    result = {"conflicts": 0, **reviews.aggregate(**counts)}
    if windows:
        updates = windows_update.get("backlog") or {
            "label": "Windows update backlog unknown",
            "detail": "Windows Update observation unavailable.",
        }
    elif macos_updates:
        updates = macos_update_summary(macos_updates)
    elif result.get("fixes"):
        count = result["fixes"]
        updates = {
            "label": f"{count} package" + ("s" if count != 1 else "") + " with documented vendor fixes",
            "detail": "Repository update availability has not been checked.",
            "targets": asset_fix_preview(findings.filter(distro_match__component__device_id=device.pk)),
            "attention": True,
        }
    else:
        updates = {
            "label": "Update backlog unknown",
            "detail": "Repository update availability has not been checked.",
        }
    has_affected = asset.lifecycle == "active" and bool(result["affected_cves"])
    clear = False
    progress = 0
    if linux_evaluable:
        if result.get("fixed_evidence"):
            progress = verified_fix_progress(findings.filter(distro_match__component__device_id=device.pk))
        if (
            not (has_affected or result["assessment"] or result["saved"])
            and asset.lifecycle == "active"
            and positive_package_coverage(device.distro_summary, True)
        ):
            machines, _ = machine_coverage(user, [asset.organization_id])
            clear = machines.filter(pk=asset.pk, evaluated=True, partial=False).exists()
    return {
        "updates": updates,
        "updates_href": "#windows-update" if windows else "#macos-updates" if macos_updates else "#software",
        "reviews": result,
        "has_affected": has_affected,
        "clear": clear,
        "checked_packages": device.distro_summary.get("packages") if clear else None,
        "progress": progress,
    }
