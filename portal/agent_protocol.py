"""Strict endpoint observation contract and RFC 9421/9530 verification; no session authentication."""

import base64
import hashlib
import hmac
import json
import re
import uuid
from datetime import timedelta
from types import SimpleNamespace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from http_message_signatures import HTTPMessageVerifier, HTTPSignatureKeyResolver, algorithms

MAX_BYTES = 1_000_000
MAX_COMPONENTS = 5000
TAG = "bearings.agent.v1"
MACOS_SCOPE = "macos-machine"
MACOS_MANAGER = "mac-app"
COMPACT_SCOPES = {"system-packages", MACOS_SCOPE}
COMPLETE_SCOPES = COMPACT_SCOPES | {"windows-machine"}
HOMEBREW_TAP = r"[a-z0-9][a-z0-9_-]{0,62}/[a-z0-9][a-z0-9_.-]{0,62}"
MACOS_ID = r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}"
MACOS_COMPONENT = re.compile(
    rf"mac-app:(?:os|(?:unidentified|directory):[0-9a-f]{{64}}|receipt:{MACOS_ID}|bundle:{MACOS_ID}:[0-9a-f]{{64}}|"
    rf"brew:[a-z0-9][a-z0-9+._@-]{{0,127}}:[0-9a-f]{{64}})"
)
MACOS_UNRESOLVED = {
    "unidentified": "App metadata read; bundle identity needs review",
    "directory": "App directory observed; bundle metadata unavailable",
}


def macos_bundle_location(key):
    parts = key.split(":")
    if len(parts) >= 3 and parts[0] == MACOS_MANAGER and parts[1] in {"bundle", *MACOS_UNRESOLVED}:
        return parts[-1]
    return None


INVENTORY_CHECK = "bearings.agent.inventory-check.v1"
INVENTORY_GAPS = {"packages", "network", "applications"}
MACOS_INVENTORY_GAPS = {
    "macos-applications": "installed macOS applications",
    "macos-system-applications": "macOS system applications",
    "macos-installer-receipts": "macOS installer receipts",
    "macos-homebrew": "Homebrew packages",
}
COVERED = ("@method", "@path", "@authority", "content-digest", "content-type", "x-bearings-key")


def identifier(value):
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError("Use a canonical UUID")
    parsed = uuid.UUID(value)
    if str(parsed) != value:
        raise ValueError("Use a canonical UUID")
    return parsed


def public_key(value):
    try:
        raw = base64.b64decode(value, validate=True)
        if len(raw) != 32 or base64.b64encode(raw).decode() != value:
            raise ValueError
        return Ed25519PublicKey.from_public_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise ValidationError("Use a base64-encoded 32-byte Ed25519 public key") from exc


class Resolver(HTTPSignatureKeyResolver):
    def __init__(self, identity, key):
        self.identity, self.key = identity, public_key(key)

    def resolve_public_key(self, key_id):
        if key_id != self.identity:
            raise ValueError("Wrong signing identity")
        return self.key


def verify(request, raw, identity, key):
    if (
        request.GET
        or request.headers.get("Content-Encoding")
        or request.headers.get("Content-Type") != "application/json"
    ):
        raise ValueError("Unsupported envelope")
    if len(raw) > MAX_BYTES or not raw:
        raise ValueError("Invalid size")
    digest = "sha-256=:" + base64.b64encode(hashlib.sha256(raw).digest()).decode() + ":"
    if not hmac.compare_digest(digest, request.headers.get("Content-Digest", "")):
        raise ValueError("Body digest differs")
    if request.headers.get("X-Bearings-Key") != identity:
        raise ValueError("Wrong key header")
    for header in ("Signature", "Signature-Input"):
        if len(request.headers.get(header, "")) > 2048:
            raise ValueError("Oversized signature")
    if len(request.build_absolute_uri()) > 2048:
        raise ValueError("Target exceeds the reference profile")
    msg = SimpleNamespace(method=request.method, url=request.build_absolute_uri(), headers=request.headers)
    results = HTTPMessageVerifier(
        signature_algorithm=algorithms.ED25519, key_resolver=Resolver(identity, key)
    ).verify(msg, max_age=timedelta(minutes=5), expect_tag=TAG, expect_label="bearings")
    if len(results) != 1:
        raise ValueError("One signature required")
    result = results[0]
    if set(result.covered_components) != {f'"{v}"' for v in (*COVERED, "@signature-params")}:
        raise ValueError("Incomplete signature coverage")
    params = result.parameters
    if set(params) != {"created", "expires", "keyid", "alg", "nonce", "tag"}:
        raise ValueError("Unexpected signature parameters")
    now = timezone.now().timestamp()
    if not (
        now - 300 <= params["created"] <= now + 30
        and params["created"] < params["expires"] <= params["created"] + 300
        and params["expires"] >= now
    ):
        raise ValueError("Signature outside delivery window")
    identifier(params["nonce"])
    return result


def decode(raw):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("Duplicate JSON key")
            out[key] = value
        return out

    try:
        result = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Invalid number")),
        )
        pending = [(result, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 8:
                raise ValueError("JSON nesting exceeds the reference profile")
            if isinstance(value, dict):
                pending.extend((child, depth + 1) for child in value.values())
            elif isinstance(value, list):
                pending.extend((child, depth + 1) for child in value)
        return result
    except RecursionError as exc:
        raise ValueError("JSON nesting exceeds the reference profile") from exc


def exact(value, fields, optional=()):
    if (
        not isinstance(value, dict)
        or not set(fields) <= set(value)
        or set(value) - set(fields) - set(optional)
    ):
        raise ValueError("Unexpected fields")


def text(value, length, pattern=None):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= length
        or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValueError("Invalid text")
    if pattern and not re.fullmatch(pattern, value):
        raise ValueError("Invalid identifier")


def package_scope(name, scope):
    return (
        scope in COMPLETE_SCOPES
        or scope == "nginx-packages"
        and (name == "nginx" or name.startswith(("nginx-", "libnginx-mod-")))
    )


def observation_time(data):
    if type(data["sequence"]) is not int or not 1 <= data["sequence"] <= 2**63 - 1:
        raise ValueError("Invalid sequence")
    identifier(data["report_id"])
    observed = parse_datetime(data["observed_at"])
    if not observed or timezone.is_naive(observed) or observed > timezone.now() + timedelta(minutes=5):
        raise ValueError("Invalid observation time")
    return observed


def inventory_gaps(values, allowed=INVENTORY_GAPS):
    if (
        not isinstance(values, list)
        or len(values) > len(allowed)
        or any(not isinstance(value, str) or value not in allowed for value in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Invalid inventory coverage")


def inventory_check_data(data):
    exact(
        data,
        ("schema", "report_id", "sequence", "observed_at", "gaps"),
        ("baseline_id",),
    )
    inventory_gaps(data["gaps"])
    if "baseline_id" in data:
        identifier(data["baseline_id"])
    elif data["gaps"] != ["packages"]:
        raise ValueError("A completed capture requires an inventory baseline")
    return observation_time(data)


def report_data(data):
    exact(
        data,
        (
            "schema",
            "report_id",
            "sequence",
            "observed_at",
            "scope",
            "complete",
            "os",
            "components",
            "services",
        ),
        ("host", "applications", "gaps"),
    )
    if data["schema"] != TAG:
        raise ValueError("Invalid report schema")
    observed = observation_time(data)
    if (
        data["scope"]
        not in (
            "system-packages",
            "nginx-packages",
            "selected-packages",
            "configured-binaries",
            "windows-machine",
            MACOS_SCOPE,
        )
        or type(data["complete"]) is not bool
    ):
        raise ValueError("Invalid coverage")
    if "gaps" in data:
        gaps = data["gaps"]
        if data["scope"] == MACOS_SCOPE:
            inventory_gaps(gaps, MACOS_INVENTORY_GAPS)
            if bool(gaps) == data["complete"]:
                raise ValueError("macOS coverage must agree with report completeness")
        else:
            inventory_gaps(gaps)
            if data["scope"] != "system-packages" or "packages" in gaps:
                raise ValueError("Invalid full inventory coverage")
    if data["scope"] in ("selected-packages", "configured-binaries") and data["complete"]:
        raise ValueError("Selected packages cannot assert completeness")
    exact(
        data["os"],
        ("id", "version", "architecture", "kernel", "reboot_hint"),
        ("kernel_scope", "windows_update", "build", "macos_updates"),
    )
    if not isinstance(data["os"].get("kernel_scope", "unknown"), str) or data["os"].get(
        "kernel_scope", "unknown"
    ) not in {"host", "shared", "unknown"}:
        raise ValueError("Invalid kernel scope")
    for field in ("id", "version", "architecture", "kernel"):
        text(data["os"][field], 120)
    if data["os"]["reboot_hint"] not in ("present", "not_observed", "unknown"):
        raise ValueError("Invalid reboot hint")
    windows = data["scope"] == "windows-machine"
    macos = data["scope"] == MACOS_SCOPE
    if macos != (data["os"]["id"] == "macos") or ("build" in data["os"] and not macos):
        raise ValueError("macOS OS and machine scope must agree")
    if macos:
        operating = data["os"]
        text(operating.get("build"), 32, r"[0-9]{1,4}[A-Z][0-9]{1,10}[a-z]?")
        text(operating["version"], 32, r"[0-9]+\.[0-9]+(?:\.[0-9]+)?")
        text(operating["kernel"], 32, r"[0-9]+\.[0-9]+(?:\.[0-9]+)?")
        if (
            "host" in data
            or data["services"]
            or operating["architecture"] not in {"x86_64", "arm64"}
            or operating.get("kernel_scope") != "host"
            or operating["reboot_hint"] != "unknown"
        ):
            raise ValueError("macOS inventory only covers machine OS and installation metadata")
    if "macos_updates" in data["os"]:
        from .macos_updates import validate

        if not macos:
            raise ValueError("macOS update evidence requires macOS inventory")
        validate(data["os"]["macos_updates"], data["os"], observed)
    if windows != (data["os"]["id"] == "windows"):
        raise ValueError("Windows OS and machine scope must agree")
    if windows and (
        "host" in data
        or data.get("applications")
        or data["services"]
        or data["os"]["architecture"] not in ("x86", "x86_64", "arm64")
        or data["os"].get("kernel_scope") != "host"
        or ("windows_update" not in data["os"] and data["os"]["reboot_hint"] != "unknown")
    ):
        raise ValueError("Windows inventory only covers the machine OS build and registry")
    if "windows_update" in data["os"]:
        from .windows_updates import validate

        if not windows:
            raise ValueError("Windows Update evidence requires Windows inventory")
        validate(data["os"]["windows_update"], observed)
        if data["os"]["reboot_hint"] != data["os"]["windows_update"]["reboot"]:
            raise ValueError("Windows reboot observations must agree")
    if "host" in data:
        host_claim(data["host"])
    applications = data.get("applications", [])
    if (
        not isinstance(applications, list)
        or len(applications) > 16
        or (applications and data["scope"] != "system-packages")
    ):
        raise ValueError("Application manifests require a bounded independent inventory section")
    app_keys, app_paths = set(), set()
    for app in applications:
        exact(app, ("key", "manager", "name", "version", "architecture", "manifest"))
        if app["manager"] != "manifest" or app["architecture"] != "all":
            raise ValueError("Unsupported application collector")
        text(app["key"], 100, r"manifest:[a-z0-9][a-z0-9._-]{0,63}:all")
        text(app["name"], 128, r"[A-Za-z0-9][A-Za-z0-9+_. -]*")
        text(app["version"], 120, r"[A-Za-z0-9][A-Za-z0-9._+~:()/\-]*")
        evidence = app["manifest"]
        method = evidence.get("method") if isinstance(evidence, dict) else None
        if not isinstance(method, str) or method not in {
            "misp-version-json",
            "file-regex",
            "json-fields",
            "git-tag",
        }:
            raise ValueError("Unsupported application version method")
        fields = ["method", "path", "sha256"]
        if "profile_sha256" in evidence:
            fields.append("profile_sha256")
            text(evidence["profile_sha256"], 64, r"[0-9a-f]{64}")
        if "identifier" in evidence:
            fields.append("identifier")
            text(evidence["identifier"], 255)
            if evidence["identifier"].startswith("cpe:2.3:"):
                from .product_matching import valid_key

                parts = evidence["identifier"].split(":")
                if (
                    len(parts) != 13
                    or parts[2] not in {"a", "o", "h"}
                    or not all(valid_key(key) for key in parts[3:5])
                ):
                    raise ValueError("Use a concrete product CPE")
            elif not re.fullmatch(r"pkg:[a-z][a-z0-9.-]*/[^\s]+", evidence["identifier"]):
                raise ValueError("Use a product CPE or package URL, not an endpoint")
        if method == "git-tag":
            fields += ["commit", "dirty"]
            text(evidence.get("commit"), 64, r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
            if evidence.get("dirty") is not False:
                raise ValueError("Modified Git trees cannot assert a clean release version")
        if method == "misp-version-json" and (
            app["name"] != "MISP"
            or "identifier" in evidence
            or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", app["version"])
        ):
            raise ValueError("Use the fixed MISP release-file profile")
        exact(evidence, fields)
        path = app["manifest"]["path"]
        text(path, 1024)
        from pathlib import PurePosixPath

        if (
            not path.startswith("/")
            or path.startswith("//")
            or str(PurePosixPath(path)) != path
            or ".." in PurePosixPath(path).parts
            or (method == "misp-version-json" and PurePosixPath(path).name != "VERSION.json")
        ):
            raise ValueError("Use a normalized absolute manifest path")
        text(app["manifest"]["sha256"], 64, r"[0-9a-f]{64}")
        if app["key"] in app_keys or path in app_paths:
            raise ValueError("Duplicate application probe")
        app_keys.add(app["key"])
        app_paths.add(path)
    components = data["components"]
    if not isinstance(components, list) or len(components) > MAX_COMPONENTS or not components:
        raise ValueError("Use 1–5000 package observations")
    keys = set()
    managers = set()
    mac_locations = set()
    for c in components:
        if not isinstance(c, dict):
            raise ValueError("Invalid component")
        if windows:
            validate_windows_component(c)
            if c["key"] in keys:
                raise ValueError("Duplicate Windows registration")
            keys.add(c["key"])
            managers.add(c["manager"])
            continue
        if macos:
            exact(c, ("key", "manager", "name", "version", "architecture"), ("homebrew",))
            text(c["key"], 255, MACOS_COMPONENT)
            if "homebrew" in c:
                if (
                    not c["key"].startswith("mac-app:brew:")
                    or c["key"].split(":")[2] != c["name"]
                    or not c["version"]
                ):
                    raise ValueError("Homebrew provenance requires the corresponding installed keg")
                source = c["homebrew"]
                exact(source, ("tap",), ("tap_revision",))
                text(source["tap"], 127, HOMEBREW_TAP)
                if "tap_revision" in source:
                    text(source["tap_revision"], 40, r"[0-9a-f]{40}")
            text(c["name"], 128)
            if c["version"] != "":
                text(c["version"], 120)
            if c["manager"] != MACOS_MANAGER or c["architecture"] != "all" or c["key"] in keys:
                raise ValueError("Invalid or duplicate macOS installation")
            location = macos_bundle_location(c["key"])
            if location is not None:
                if location in mac_locations:
                    raise ValueError("Duplicate macOS app location")
                mac_locations.add(location)
            if c["key"].startswith("mac-app:directory:") and c["version"]:
                raise ValueError("An app directory without metadata cannot declare a version")
            keys.add(c["key"])
            managers.add(c["manager"])
            continue
        binary = c.get("manager") == "binary"
        fields = ("key", "manager", "name", "version", "architecture")
        if not binary and "source" in c:
            exact(c["source"], ("name", "version"))
            if c.get("manager") != "dpkg":
                raise ValueError("Source package metadata requires dpkg")
            text(c["source"]["name"], 128, r"[a-z0-9][a-z0-9+.-]*")
            text(c["source"]["version"], 120)
            fields = (*fields, "source")
        exact(c, (*fields, "binary") if binary else fields)
        if c["manager"] not in ("dpkg", "rpm", "binary"):
            raise ValueError("Unsupported collector")
        text(c["name"], 128, r"[A-Za-z0-9][A-Za-z0-9+_.-]*")
        text(c["architecture"], 64, r"[A-Za-z0-9][A-Za-z0-9_.-]*")
        text(c["version"], 120)
        base = f"{c['manager']}:{c['name']}:{c['architecture']}"
        allowed = {base}
        if c["manager"] == "rpm":
            allowed.add(base + "@" + c["version"])
        if binary:
            if data["scope"] != "configured-binaries" or len(components) > 16:
                raise ValueError("Binary observations require a separate bounded scope")
            text(c["key"], 255, r"binary:[a-z0-9][a-z0-9._-]{0,63}:" + re.escape(c["architecture"]))
            exact(c["binary"], ("path", "sha256"))
            path = c["binary"]["path"]
            text(path, 1024)
            from pathlib import PurePosixPath

            if (
                not path.startswith("/")
                or path.startswith("//")
                or str(PurePosixPath(path)) != path
                or ".." in PurePosixPath(path).parts
            ):
                raise ValueError("Use an absolute normalized binary path")
            text(c["binary"]["sha256"], 64, r"[0-9a-f]{64}")
            allowed = {c["key"]}
        elif data["scope"] == "configured-binaries":
            raise ValueError("Package observations cannot claim binary coverage")
        if c["key"] not in allowed or len(c["key"]) > 255 or c["key"] in keys:
            raise ValueError("Duplicate or invalid package identity")
        if data["scope"] == "nginx-packages" and not package_scope(c["name"], data["scope"]):
            raise ValueError("Out-of-scope package")
        keys.add(c["key"])
        managers.add(c["manager"])
    if windows and sum(c["windows"]["kind"] == "os" for c in components) != 1:
        raise ValueError("Windows snapshot requires exactly one OS observation")
    if windows:
        operating_system = next(c for c in components if c["windows"]["kind"] == "os")
        if (
            operating_system["version"] != data["os"]["version"]
            or data["os"]["kernel"] != data["os"]["version"]
        ):
            raise ValueError("Windows OS build observations must agree")
    if macos and not any(
        c["key"] == "mac-app:os" and c["name"] == "macOS" and c["version"] == data["os"]["version"]
        for c in components
    ):
        raise ValueError("macOS snapshot requires its reported OS version")
    if len(managers) != 1:
        raise ValueError("One package database per snapshot")
    if not isinstance(data["services"], list) or len(data["services"]) > 1:
        raise ValueError("Unsupported runtime observations")
    if data["scope"] == "configured-binaries" and data["services"]:
        raise ValueError("Configured binary versions do not assert runtime coverage")
    for s in data["services"]:
        exact(s, ("name", "state", "coverage"))
        if (
            s["name"] != "nginx"
            or s["state"] not in ("executable_matches", "different_executable", "not_running", "unknown")
            or s["coverage"] not in ("main_process_only", "cgroup_processes", "unavailable")
        ):
            raise ValueError("Invalid service observation")
        if s["state"] == "executable_matches" and s["coverage"] == "unavailable":
            raise ValueError("Runtime coverage missing")
    return observed


def host_claim(value):
    """Local hostname and interface addresses are declarations, never identity or authority proofs."""
    import ipaddress

    exact(value, ("hostname", "addresses"))
    text(value["hostname"], 180, r"[A-Za-z0-9][A-Za-z0-9_.-]{0,179}")
    if not isinstance(value["addresses"], list) or len(value["addresses"]) > 64:
        raise ValueError("Use at most 64 configured interface addresses")
    seen = set()
    for entry in value["addresses"]:
        exact(entry, ("interface", "address"))
        text(entry["interface"], 64, r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,63}")
        text(entry["address"], 64)
        address = ipaddress.ip_interface(entry["address"])
        if (
            address.ip.is_loopback
            or address.ip.is_link_local
            or address.ip.is_multicast
            or address.ip.is_unspecified
        ):
            raise ValueError("Only configured unicast non-loopback/link-local addresses are supported")
        if str(address) != entry["address"] or (entry["interface"], str(address)) in seen:
            raise ValueError("Duplicate or noncanonical address declaration")
        seen.add((entry["interface"], str(address)))
    return value


def validate_windows_component(c):
    """Machine registry locations identify observations, never confirmed CVE products."""
    exact(c, ("key", "manager", "name", "version", "architecture", "windows"))
    if c["manager"] != "win-reg" or c["architecture"] != "all":
        raise ValueError("Unsupported Windows collector")
    text(c["name"], 128)
    if c["version"] != "":
        text(c["version"], 120)
    evidence = c["windows"]
    exact(
        evidence,
        ("kind", "registry_key", "view", "publisher", "edition", "release"),
        optional=("installation_type", "servicing_channel", "update_line"),
    )
    if "installation_type" in evidence:
        if evidence["kind"] != "os":
            raise ValueError("Installation type belongs to OS evidence")
        if evidence["installation_type"] != "":
            text(evidence["installation_type"], 120)
    for field, choices in {
        "servicing_channel": {"gac", "ltsc", "unknown"},
        "update_line": {"regular", "hotpatch", "esu", "unknown"},
    }.items():
        if field in evidence and (
            evidence["kind"] != "os" or not isinstance(evidence[field], str) or evidence[field] not in choices
        ):
            raise ValueError("Invalid Windows servicing evidence")
    for field, length in (("publisher", 255), ("edition", 120), ("release", 120)):
        if evidence[field] != "":
            text(evidence[field], length)
    text(evidence["registry_key"], 1024)
    if evidence["kind"] == "os":
        expected = "win-reg:os:all"
        if (
            evidence["view"] != "native"
            or evidence["registry_key"] != r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
            or not re.fullmatch(r"[0-9]+\.[0-9]+", c["version"])
        ):
            raise ValueError("Invalid Windows OS evidence")
    elif evidence["kind"] == "program":
        prefix = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
        path = evidence["registry_key"]
        if (
            evidence["view"] not in ("32", "64")
            or not path.startswith(prefix)
            or not path[len(prefix) :]
            or "\\" in path[len(prefix) :]
            or evidence["edition"] != ""
            or evidence["release"] != ""
        ):
            raise ValueError("Use a machine uninstall registration in an explicit registry view")
        identity = hashlib.sha256((evidence["view"] + ":" + path.casefold()).encode()).hexdigest()
        expected = "win-reg:" + identity + ":all"
    else:
        raise ValueError("Unsupported Windows observation kind")
    if c["key"] != expected:
        raise ValueError("Windows identity differs from registry evidence")
