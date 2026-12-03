"""Read-only update observations from the enrolled Mac and the existing Homebrew catalog."""

from copy import deepcopy
from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime

SOURCES = {"apple": "Apple Software Update", "homebrew": "Homebrew formulae"}


def validate(value, operating, observed):
    from .agent_protocol import exact, text

    exact(value, ("build", "checked_at", *SOURCES))
    if value["build"] != operating["build"]:
        raise ValueError("macOS update evidence must match the reported build")
    text(value["checked_at"], 40)
    checked = parse_datetime(value["checked_at"])
    if (
        not checked
        or timezone.is_naive(checked)
        or not observed - timedelta(days=2) <= checked <= observed + timedelta(minutes=5)
    ):
        raise ValueError("Invalid macOS update check time")
    for source in SOURCES:
        group = value[source]
        exact(group, ("status", "items"))
        if (
            group["status"] not in {"ok", "error", "unavailable"}
            or not isinstance(group["items"], list)
            or len(group["items"]) > 100
            or group["status"] != "ok"
            and group["items"]
        ):
            raise ValueError("Invalid macOS update coverage")
        seen = set()
        for item in group["items"]:
            exact(item, ("name", "installed", "available"))
            text(item["name"], 200)
            text(item["available"], 120)
            if source != "apple" or item["installed"] != "":
                text(item["installed"], 120)
            if item["name"] in seen:
                raise ValueError("Duplicate macOS update entry")
            seen.add(item["name"])


def merge_os(previous, current):
    old = previous.get("macos_updates", {})
    raw = current.get("macos_updates")
    if raw is None:
        if old:
            current["macos_updates"] = {**old, "included": False}
        return current
    checked = parse_datetime(raw["checked_at"])
    previous_check = parse_datetime(old["checked_at"]) if old else None
    if previous_check and checked < previous_check:
        return {**current, "macos_updates": {**old, "included": False}}
    retained = deepcopy(old.get("last_success", {}))
    for source in SOURCES:
        if raw[source]["status"] == "ok":
            retained[source] = {
                "build": raw["build"],
                "checked_at": raw["checked_at"],
                "items": raw[source]["items"],
            }
    return {**current, "macos_updates": {**raw, "included": True, "last_success": retained}}


def presentation(device):
    from .agents import current

    evidence = device.os.get("macos_updates", {})
    checked = parse_datetime(evidence["checked_at"]) if evidence else None
    fresh = bool(
        checked
        and evidence.get("included")
        and current(device)
        and not device.stale
        and evidence["build"] == device.os.get("build")
        and checked >= timezone.now() - timedelta(hours=12)
    )
    return [
        {
            "source": source,
            "label": label,
            "checked_at": checked,
            "current": fresh and evidence[source]["status"] == "ok",
            "status": evidence.get(source, {}).get("status", "unavailable"),
            "items": evidence[source]["items"] if fresh and evidence[source]["status"] == "ok" else [],
            "last_success": evidence.get("last_success", {}).get(source),
        }
        for source, label in SOURCES.items()
    ]
