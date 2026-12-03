"""Shared public release observations. A publication never attests local update availability."""

import re
from datetime import timedelta
from time import monotonic
from urllib.parse import unquote

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from .connectors.http import ConnectorError, approved_base, request_json
from .models import Installation, SoftwareReleaseSource
from .vendor_version_profiles import numeric

REFRESH = timedelta(hours=12)
MAX_AGE = timedelta(hours=36)
BASES = {
    "github": "https://api.github.com",
    "cask": "https://formulae.brew.sh",
    "store": "https://itunes.apple.com",
}
LOCATORS = {
    "github": r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}",
    "cask": r"[a-z0-9][a-z0-9+._@-]{0,127}",
    "store": r"[1-9][0-9]{0,15}",
}
BUNDLE_PREFIX = "pkg:generic/macos-bundle/"


def validate_source(source):
    if not re.fullmatch(r"(?:pkg:|cpe:2\.3:)[!-~]+", source.identifier, re.ASCII) or any(
        c in source.identifier for c in "<>\x22"
    ):
        raise ValidationError({"identifier": "Use the exact versionless product identifier from inventory."})
    if source.adapter:
        if not re.fullmatch(LOCATORS.get(source.adapter, r"(?!)"), source.locator):
            raise ValidationError(
                {"locator": "Use a GitHub owner/repository, cask token or numeric App Store ID."}
            )
        if source.adapter == "store" and not source.identifier.startswith(BUNDLE_PREFIX):
            raise ValidationError(
                {"identifier": "An App Store release source requires an exact macOS bundle ID."}
            )
    elif source.locator:
        raise ValidationError({"adapter": "Select the release source type."})
    if source.cve_vendor or source.cve_product or source.cve_profile:
        from .product_matching import valid_key

        if not valid_key(source.cve_vendor) or not valid_key(source.cve_product):
            raise ValidationError("Use both exact lowercase public CVE catalog keys.")
        if source.cve_profile not in ("", "numeric", "numeric_v"):
            raise ValidationError({"cve_profile": "Select a supported version profile."})
    elif not source.adapter:
        raise ValidationError("Configure a public release source or a CVE catalog mapping.")


def display_url(source):
    if source.adapter == "github":
        return f"https://github.com/{source.locator}/releases/latest"
    if source.adapter == "cask":
        return f"https://formulae.brew.sh/cask/{source.locator}"
    return f"https://apps.apple.com/us/app/id{source.locator}"


def version_from_source(source):
    validate_source(source)
    if not source.adapter:
        raise ConnectorError("No public release source configured.")
    base = approved_base(BASES[source.adapter])
    options = {"timeout": 8, "deadline": monotonic() + 10}
    if source.adapter == "github":
        data = request_json(
            "GET",
            f"{base}/repos/{source.locator}/releases/latest",
            headers={"Accept": "application/vnd.github+json"},
            **options,
        )
        version = (
            data.get("tag_name") if data.get("draft") is False and data.get("prerelease") is False else None
        )
    elif source.adapter == "cask":
        data = request_json("GET", f"{base}/api/cask/{source.locator}.json", **options)
        version = data.get("version") if data.get("token") == source.locator else None
    else:
        data = request_json(
            "GET", f"{base}/lookup", params={"id": source.locator, "country": "us"}, **options
        )
        identity = unquote(source.identifier.removeprefix(BUNDLE_PREFIX))
        results = data.get("results")
        item = results[0] if isinstance(results, list) and len(results) == 1 else None
        version = (
            item.get("version")
            if isinstance(item, dict)
            and item.get("bundleId") == identity
            and str(item.get("trackId")) == source.locator
            else None
        )
    if numeric(version, allow_v=True) is None:
        raise ConnectorError("Source did not return a comparable stable version for this software.")
    return version


def refresh_due(limit):
    installations = Installation.objects.filter(
        product__identifier=OuterRef("identifier"),
        asset__lifecycle="active",
        asset__organization_id=F("product__organization_id"),
        asset__source__organization_id=F("product__organization_id"),
    )
    now = timezone.now()
    candidates = (
        SoftwareReleaseSource.objects.filter(
            Q(last_attempt__isnull=True) | Q(last_attempt__lt=now - REFRESH),
            Exists(installations),
            enabled=True,
        )
        .exclude(adapter="")
        .order_by(Coalesce("last_attempt", "checked_at").asc(nulls_first=True), "pk")
    )
    results = {"checked": 0, "failed": 0}
    for pk in list(candidates.values_list("pk", flat=True)[:limit]):
        with transaction.atomic():
            source = candidates.select_for_update().filter(pk=pk).first()
            if source is None:
                continue
            attempt = timezone.now()
            source.last_attempt = attempt
            source.save(update_fields=["last_attempt"])
        expected = SoftwareReleaseSource.objects.filter(
            pk=pk,
            identifier=source.identifier,
            adapter=source.adapter,
            locator=source.locator,
            last_attempt=attempt,
            enabled=True,
        )
        try:
            version = version_from_source(source)
        except (ConnectorError, ValidationError):
            results["failed"] += expected.update(error=True)
        else:
            results["checked"] += expected.update(version=version, checked_at=timezone.now(), error=False)
    return results
