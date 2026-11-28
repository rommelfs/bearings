"""MISP JSON search is POST, but reads only. No push, publish or synchronization-user API."""

import json
import os
import time
import uuid
from dataclasses import dataclass
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables
from .http import (
    ConnectorError,
    ResponseDeadlineExceeded,
    ResponseTooLarge,
    UpstreamReadTimeout,
    approved_base,
    request_json,
)

PAGE_SIZE = 10
MAX_EVENTS = 500
MAX_BYTES = 20_000_000
MAX_SECONDS = 30
PAGE_SIZES = (10, 5, 1)


class MISPRefreshError(ConnectorError):
    """A fixed MISP refresh diagnostic suitable for displaying to the owner."""


class MISPRefreshCapacityExceeded(MISPRefreshError):
    """The selected time window exceeds the bounded cache or upstream read time."""


@dataclass
class MISPContinuation:
    rows: list
    page_size: int
    binding: str
    complete: bool = False
    manifest_page_size: int = 50

    def state(self):
        return {
            "rows": self.rows,
            "page_size": self.page_size,
            "binding": self.binding,
            "complete": self.complete,
            "manifest_page_size": self.manifest_page_size,
        }


def smaller_page(size):
    return next(candidate for candidate in PAGE_SIZES if candidate < size and size % candidate == 0)


@sensitive_variables()
def snapshot(source, *, resume=None, resumable=False, window=None):
    source.full_clean()
    if not source.enabled:
        raise ConnectorError("MISP source is disabled")
    if source.credential_kind == "encrypted":
        from portal.misp_credentials import decrypt

        token = decrypt(source)
    else:
        token = os.getenv(source.token_env_var, "").strip()
    if not token or "\r" in token or "\n" in token:
        raise ConnectorError("MISP credential reference is unavailable or invalid")
    base = approved_base(source.base_url, source.allow_private)
    deadline = time.monotonic() + MAX_SECONDS
    headers = {"Authorization": token, "Accept": "application/json"}
    try:
        identity = request_json(
            "GET", base + "/users/view/me", headers=headers, timeout=10, deadline=deadline
        )
    except ResponseTooLarge:
        raise MISPRefreshError("MISP account response exceeds the 2 MB limit.") from None
    except UpstreamReadTimeout:
        raise MISPRefreshError("MISP account verification timed out.") from None
    user = identity.get("User", {})
    if not isinstance(user, dict) or str(user.get("id")) != str(source.misp_user_id):
        raise ConnectorError("MISP key owner does not match the pinned personal identity")

    # Both native credentials and the local authorization context must match across slices.
    binding = salted_hmac(
        "bearings.misp.refresh.v1",
        json.dumps(
            [
                source.pk,
                source.owner_id,
                source.organization_id,
                source.server_id,
                source.misp_user_id,
                source.credential_kind,
                str(source.credential_nonce),
                source.credential_ciphertext,
                source.token_env_var,
                base,
                source.allow_private,
                token,
                window,
            ]
        ),
        algorithm="sha256",
    ).hexdigest()
    resume = resume if resume and resume["binding"] == binding else None
    rows = list(resume["rows"]) if resume else []
    if resume and resume.get("complete"):
        smaller = verify_manifest(base, headers, rows, deadline, window, resume.get("manifest_page_size", 50))
        if smaller is not None and resumable:
            return MISPContinuation(
                rows, resume["page_size"], binding, complete=True, manifest_page_size=smaller
            )
        if smaller is not None:
            raise MISPRefreshCapacityExceeded(
                "MISP could not verify the staged events within the refresh time budget."
            )
        return rows
    size = resume["page_size"] if resume else PAGE_SIZE
    initial_position = (len(rows), size)
    identities = {event["uuid"] for event in rows}
    total_bytes = sum(len(json.dumps(event, ensure_ascii=True).encode()) for event in rows)
    last_id = int(rows[-1]["id"]) if rows else 0

    # Confirm the last collected page before advancing a resumed scan.
    checking_boundary = bool(rows)
    while True:
        if time.monotonic() >= deadline:
            if resumable and (len(rows), size) != initial_position:
                return MISPContinuation(rows, size, binding)
            raise MISPRefreshCapacityExceeded(
                "MISP could not complete a page within the refresh time budget."
            )
        page_number = len(rows) // size + (0 if checking_boundary else 1)
        try:
            page = event_page(base, headers, page_number, size, deadline, window=window)
        except ResponseTooLarge:
            if checking_boundary:
                raise MISPRefreshError(
                    "MISP changed the previous page during refresh. The scan will restart."
                ) from None
            if size == 1:
                raise MISPRefreshCapacityExceeded(
                    "The MISP response for one event exceeds the 2 MB limit."
                ) from None
            size = smaller_page(size)
            continue
        except UpstreamReadTimeout:
            if size == 1:
                raise MISPRefreshCapacityExceeded(
                    "MISP did not respond in time to a request for one event."
                ) from None
            size = smaller_page(size)
            continue
        except ResponseDeadlineExceeded:
            if resumable and (len(rows), size) != initial_position:
                return MISPContinuation(rows, size, binding)
            if resumable and size > 1:
                return MISPContinuation(rows, smaller_page(size), binding)
            raise MISPRefreshCapacityExceeded(
                "MISP could not complete a page within the refresh time budget."
            ) from None
        if checking_boundary:
            if page != rows[-size:]:
                raise MISPRefreshError(
                    "MISP changed the previous page during refresh. The scan will restart."
                )
            checking_boundary = False
            continue
        for event in page:
            native_id = int(event["id"])
            if event["uuid"] in identities or native_id <= last_id:
                raise MISPRefreshError("MISP changed event order or repeated events during refresh.")
            total_bytes += len(json.dumps(event, ensure_ascii=True).encode())
            if total_bytes > MAX_BYTES or len(rows) >= MAX_EVENTS:
                raise MISPRefreshCapacityExceeded("MISP snapshot exceeds the 500-event or 20 MB total limit.")
            last_id = native_id
            identities.add(event["uuid"])
            rows.append(event)
        if len(page) < size:
            if resume:
                return MISPContinuation(rows, size, binding, complete=True)
            return rows


@sensitive_variables()
def event_page(base, headers, page, size, deadline, *, metadata=False, window=None):
    body = request_json(
        "POST",
        base + "/events/restSearch",
        headers=headers,
        json={
            "returnFormat": "json",
            "page": page,
            "limit": size,
            "order": "id ASC",
            "metadata": metadata,
            "withAttachments": False,
            "excludeLocalTags": False,
            "deleted": False,
            **({"event_timestamp": list(window)} if window else {}),
        },
        timeout=10,
        deadline=deadline,
    )
    if set(body) != {"response"} or not isinstance(body["response"], list):
        raise ConnectorError("Unsupported MISP event-search envelope; no cached data changed")
    if len(body["response"]) > size:
        raise ConnectorError("MISP ignored the page limit")
    events = [validate_event(wrapper) for wrapper in body["response"]]
    if window and any(not window[0] <= int(event["timestamp"]) <= window[1] for event in events):
        raise MISPRefreshError("MISP returned events outside the requested time window.")
    return events


@sensitive_variables()
def verify_manifest(base, headers, rows, deadline, window, size):
    """Confirm that staged events are still visible and the ordered revision set is unchanged."""
    expected = [(int(row["id"]), row["uuid"], int(row["timestamp"])) for row in rows]
    offset, initial_size = 0, size
    while time.monotonic() < deadline:
        try:
            page = event_page(base, headers, offset // size + 1, size, deadline, metadata=True, window=window)
        except ResponseTooLarge:
            if size == 1:
                raise MISPRefreshError(
                    "MISP could not verify the staged events within the response limit."
                ) from None
            size = smaller_page(size)
            continue
        except UpstreamReadTimeout:
            if size == 1:
                raise MISPRefreshCapacityExceeded(
                    "MISP timed out while verifying the revision of one event."
                ) from None
            size = smaller_page(size)
            continue
        except ResponseDeadlineExceeded:
            break
        actual = [(int(event["id"]), event["uuid"], int(event["timestamp"])) for event in page]
        if actual != expected[offset : offset + size]:
            raise MISPRefreshError(
                "MISP event visibility or revisions changed during refresh. The scan will restart."
            )
        offset += len(page)
        if len(page) < size:
            return None
    if size < initial_size:
        return size
    raise MISPRefreshCapacityExceeded(
        "MISP could not verify the staged events within the refresh time budget."
    )


def validate_event(wrapper):
    try:
        if not isinstance(wrapper, dict) or set(wrapper) != {"Event"}:
            raise ValueError()
        event = wrapper["Event"]
        if not isinstance(event, dict):
            raise ValueError()
        uuid.UUID(event["uuid"])
        if str(uuid.UUID(event["uuid"])) != event["uuid"]:
            raise ValueError()
        for field in ["id", "timestamp"]:
            value = event[field]
            if isinstance(value, bool) or not str(value).isdigit() or not 0 < int(value) < 2**63:
                raise ValueError()
        if not isinstance(event["info"], str) or not 1 <= len(event["info"]) <= 1000:
            raise ValueError()
        if str(event["distribution"]) not in {"0", "1", "2", "3", "4"}:
            raise ValueError()
        if event.get("deleted") not in (None, False, 0, "0"):
            raise ValueError()
        for key in ["Attribute", "Object", "Tag", "Galaxy"]:
            if key in event and not isinstance(event[key], list):
                raise ValueError()
        # Preserve unmodified nested policy/evidence, including unrecognized fields. No redistribution inference.
        return event
    except (KeyError, ValueError, TypeError, AttributeError):
        raise ConnectorError("Invalid/incomplete MISP event; entire snapshot retained unchanged") from None
