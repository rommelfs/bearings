"""Declarative numeric version evaluation for a tenant-owned product watch."""

import re

NUMERIC_SCHEMES = {"numeric", "numeric_v"}
QUALIFIERS = ("platforms", "modules", "programRoutines", "programFiles", "collectionURL", "repo")


def numeric(value, *, allow_v=False):
    if not isinstance(value, str):
        return None
    if allow_v:
        value = value.removeprefix("v")
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,7}){1,3}", value, re.ASCII):
        return None
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (4 - len(parts))


def evaluate(scheme, installation, entries):
    prefix = "Organization-configured numeric version profile. "
    current = numeric(installation.version, allow_v=scheme == "numeric_v")
    if current is None or not entries or installation.build or installation.edition:
        return "unknown", prefix + "A comparable release and complete identity are required."
    statuses = set()
    for item in entries:
        versions = item.get("versions")
        if any(item.get(key) for key in QUALIFIERS) or not isinstance(versions, list) or not versions:
            return "unknown", prefix + "Source has additional or unsupported selectors."
        for entry in versions:
            if (
                not isinstance(entry, dict)
                or entry.get("status") not in ("affected", "unaffected", "unknown")
                or entry.get("changes")
                or entry.get("versionType") not in (None, "custom", "semver")
            ):
                return "unknown", prefix + "Source contains an unsupported version rule."
            low = numeric(entry.get("version"), allow_v=scheme == "numeric_v")
            exclusive, inclusive = entry.get("lessThan"), entry.get("lessThanOrEqual")
            upper = exclusive or inclusive
            high = numeric(upper, allow_v=scheme == "numeric_v")
            if low is None or exclusive and inclusive or upper is not None and (high is None or low > high):
                return "unknown", prefix + "Source interval cannot be compared under this profile."
            matches = (
                current == low
                if high is None
                else low <= current and (current < high if exclusive else current <= high)
            )
            if matches:
                statuses.add(entry["status"])
    if statuses == {"affected"}:
        return "potential", prefix + "The installed version matches an explicit affected rule."
    if statuses == {"unaffected"}:
        return "not_affected", prefix + "The installed version matches an explicit unaffected rule."
    return "unknown", prefix + "The source has no unambiguous matching rule for the installed version."
