"""Conservative comparison of Apple CNA macOS branch releases and fixed thresholds."""

import re

from django.utils import timezone

from .vendor_version_profiles import QUALIFIERS, numeric

RULE = "apple-macos-release-branches/v1"
PRODUCT = "pkg:generic/macos-os/macos"
WATCH = ("apple", "macos")
APPLE_CNA = "286789f9-fbc2-4510-9f9a-43facdede74c"
ADVISORY = re.compile(r"https://support\.apple\.com/(?:[a-z]{2}-[a-z]{2}/)?[0-9]{6}", re.I | re.ASCII)


def is_macos(watch):
    return watch.product.identifier == PRODUCT and (watch.vendor, watch.product_key) == WATCH


def context(installation):
    component = getattr(installation, "agent_component", None)
    if not component or component.key != "mac-app:os" or not installation.is_operating_system:
        return {}
    device = component.device
    build = component.package_identity.get("build")
    if (
        component.missing_since
        or component.stale
        or not device.enabled
        or device.expires_at <= timezone.now()
        or device.asset_id != installation.asset_id
        or device.organization_id != installation.product.organization_id
        or device.source_id != installation.asset.source_id
        or device.os.get("id") != "macos"
        or device.os.get("build") != build
        or not isinstance(build, str)
        or not re.fullmatch(r"[0-9]{1,4}[A-Z][0-9]{1,10}", build)
        or component.version != installation.version
    ):
        return {}
    return {"version": component.version, "build": build}


def evaluate(installation, cna, entries, evidence):
    prefix = "Apple macOS release comparison. "
    metadata = cna.get("providerMetadata")
    references = cna.get("references")
    if not isinstance(metadata, dict) or not isinstance(references, list):
        return "unknown", prefix + "An Apple-published macOS advisory is required."
    advisory = next(
        (
            ref["url"]
            for ref in references
            if isinstance(ref, dict) and isinstance(ref.get("url"), str) and ADVISORY.fullmatch(ref["url"])
        ),
        "",
    )
    if metadata.get("orgId") != APPLE_CNA or not advisory or not entries:
        return "unknown", prefix + "An Apple-published macOS advisory is required."
    current = numeric(evidence.get("version"))
    if current is None or installation.edition:
        return "unknown", prefix + "Current macOS version and build evidence is required."
    prefix += f"Installed {evidence['version']} (build {evidence['build']}). "
    affected = False
    relevant = []
    for item in entries:
        versions = item.get("versions")
        if any(item.get(key) for key in QUALIFIERS) or not isinstance(versions, list) or not versions:
            return "unknown", prefix + "The source has unsupported product or architecture selectors."
        for rule in versions:
            if (
                not isinstance(rule, dict)
                or rule.get("status") != "affected"
                or rule.get("versionType") not in ("custom", "semver")
                or rule.get("changes")
                or rule.get("lessThanOrEqual")
            ):
                return (
                    "unknown",
                    prefix + "The advisory has rules outside the supported Apple release format.",
                )
            raw_fix = rule.get("lessThan")
            fix = numeric(raw_fix)
            low_raw = rule.get("version")
            low = numeric(low_raw)
            if (
                fix is None
                or low_raw not in ("0", "unspecified")
                and (low is None or low[0] != fix[0] or low >= fix)
            ):
                return "unknown", prefix + "The advisory does not provide a comparable branch boundary."
            if current[0] == fix[0]:
                relevant.append((fix, raw_fix))
                affected |= (low is None or low <= current) and current < fix
    if not relevant:
        return (
            "unknown",
            prefix + "Apple does not document a fixed release for this installed branch in this advisory.",
        )
    fix, label = max(relevant)
    if affected:
        return (
            "potential",
            prefix
            + f"Published affected release range matches. Apple fixed release for this branch: {label}.",
        )
    if current >= fix:
        return (
            "not_affected",
            prefix + f"Installed release reaches the Apple fixed release {label} for this branch.",
        )
    return "unknown", prefix + "The installed release precedes the stated affected interval."
