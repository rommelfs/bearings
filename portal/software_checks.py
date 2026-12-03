"""Shared per-installation update and CVE status for both software inventories."""

from django.utils import timezone

from . import macos_updates
from .models import SoftwareReleaseSource
from .software_releases import MAX_AGE, display_url
from .vendor_version_profiles import numeric


UPDATE_FILTERS = {
    "": "All software",
    "device_updates": "Update reported by device",
    "catalog_newer": "Newer version in catalog",
    "device_clear": "No update reported by device",
    "catalog_current": "No newer version in catalog",
    "unknown": "Update status unknown",
}


def watch_coverage(watch):
    if not watch:
        return (
            "No automatic CVE check configured",
            "A CVE catalog identity is needed for this product.",
        )
    if not watch.enabled:
        return "Automatic checks paused", "The saved product watch is explicitly disabled."
    if watch.requested or watch.stale or not watch.last_attempt:
        return (
            "Current evaluation unavailable",
            "Waiting for a complete current refresh of the configured product source.",
        )
    if watch.summary.get("cves") == 0:
        return "No advisories returned by the source", "The configured catalog may have incomplete coverage."
    return "CVE catalog refreshed", "Open the evaluation for this installed version."


def release_status(installation, source, mac_checks):
    if installation.asset.lifecycle != "active" or installation.asset.missing_since:
        return {"label": "Update status unavailable for retained inventory"}
    if not installation.version:
        return {"label": "Installed version missing"}
    component = getattr(installation, "agent_component", None)
    if component:
        device = component.device
        if (
            device.asset_id != installation.asset_id
            or device.organization_id != installation.product.organization_id
            or device.source_id != installation.asset.source_id
            or component.missing_since
            or component.stale
            or not device.enabled
            or device.expires_at <= timezone.now()
            or not device.inventory_is_applied
            or component.version != installation.version
        ):
            return {"label": "Current software observation needed"}
        if (
            component.manager == "win-reg"
            and component.key == "win-reg:os:all"
            and installation.is_operating_system
        ):
            from .windows_updates import presentation

            backlog = presentation(device).get("backlog", {})
            return {
                "label": backlog.get("label", "Windows update backlog unknown"),
                "bucket": backlog.get("bucket", "unknown"),
                "asset_anchor": "windows-update",
            }
        if component.manager == "mac-app":
            if device.pk not in mac_checks:
                mac_checks[device.pk] = {
                    group["source"]: group for group in macos_updates.presentation(device)
                }
            checks = mac_checks[device.pk]
            if component.key == "mac-app:os" and installation.is_operating_system:
                apple = checks["apple"]
                return {
                    "label": (
                        f"Apple reports {len(apple['items'])} available system updates"
                        if apple["current"] and apple["items"]
                        else "No updates reported in Apple's last check"
                        if apple["current"]
                        else "Apple update status unavailable"
                    ),
                    "bucket": ("device_updates" if apple["items"] else "device_clear")
                    if apple["current"]
                    else "unknown",
                    "checked_at": apple["checked_at"] if apple["current"] else None,
                    "asset_anchor": "macos-updates",
                }
            if component.key.startswith("mac-app:brew:"):
                homebrew = checks["homebrew"]
                items = [
                    item
                    for item in homebrew["items"]
                    if item["name"].rsplit(" (", 1)[0] == component.name
                    and installation.version in item["installed"].split(", ")
                ]
                return {
                    "label": (
                        "Homebrew update candidate available"
                        if items
                        else "No matching update in the local Homebrew check"
                        if homebrew["current"]
                        else "Homebrew update status unavailable"
                    ),
                    "bucket": ("device_updates" if items else "device_clear")
                    if homebrew["current"]
                    else "unknown",
                    "version": ", ".join(sorted({item["available"] for item in items})),
                    "version_label": "Update candidate",
                    "checked_at": homebrew["checked_at"] if homebrew["current"] else None,
                    "asset_anchor": "macos-updates",
                    "homebrew_identity": component.package_source.get("tap") or "Tap not recorded",
                }

    if installation.product.identifier.startswith(("pkg:deb/", "pkg:rpm/")):
        return {"label": "Check the host package repositories for available updates"}
    if not source or not source.adapter:
        if installation.product.identifier.startswith("pkg:generic/macos-receipt/"):
            return {"label": "Installer receipt", "detail": "Check the installed app for updates."}
        return {"label": "Update status unknown", "detail": "No verified update source for this product."}
    if not source.enabled:
        return {"label": "Release source paused"}
    status = {
        "source": "Apple App Store (US)" if source.adapter == "store" else source.get_adapter_display(),
        "url": display_url(source),
        "version_label": "Published version",
    }
    if not source.checked_at or source.error or source.checked_at < timezone.now() - MAX_AGE:
        return {**status, "label": "Current release information unavailable"}
    installed = numeric(installation.version, allow_v=True)
    published = numeric(source.version, allow_v=True)
    status.update(version=source.version, checked_at=source.checked_at)
    if installed is None or published is None or installation.edition or installation.build:
        return {**status, "label": "Release available for comparison; version or variant needs review"}
    if published > installed:
        return {
            **status,
            "label": "Newer version published",
            "bucket": "catalog_newer",
            "detail": "Check the app or its installation channel for the update.",
        }
    if published == installed:
        return {**status, "label": "Installed version matches this catalog", "bucket": "catalog_current"}
    return {**status, "label": "Installed version is newer than this catalog", "bucket": "catalog_current"}


def release_sources(identifiers):
    return {
        source.identifier: source
        for source in SoftwareReleaseSource.objects.filter(identifier__in=identifiers)
    }


def filter_updates(installations, bucket):
    sources = release_sources(installations.order_by().values("product__identifier").distinct())
    mac_checks = {}
    matches = [
        item.pk
        for item in installations.iterator(chunk_size=200)
        if release_status(item, sources.get(item.product.identifier), mac_checks).get("bucket", "unknown")
        == bucket
    ]
    return installations.filter(pk__in=matches)


def decorate(installations):
    sources = release_sources({item.product.identifier for item in installations})
    mac_checks = {}
    for item in installations:
        item.update_status = release_status(item, sources.get(item.product.identifier), mac_checks)
        watch = getattr(item.product, "watch", None)
        if watch is None and item.product.identifier.startswith("pkg:generic/macos-receipt/"):
            item.cve_watch_status = ("Installer receipt", "Use the installed app to assess vulnerabilities.")
        else:
            item.cve_watch_status = watch_coverage(watch)
