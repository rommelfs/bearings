"""Operator-configured destinations only. No redirects or caller-controlled URLs."""

import ipaddress
import json
import os
import socket
import time
from urllib.parse import urlsplit
import httpx
from django.conf import settings
from django.views.decorators.debug import sensitive_variables


class ConnectorError(Exception):
    pass


class ResponseTooLarge(ConnectorError):
    """A bounded response was rejected, without exposing its body or destination."""


class ResponseDeadlineExceeded(ConnectorError):
    """A request passed the caller’s overall response deadline."""


class UpstreamReadTimeout(ConnectorError):
    """The upstream did not deliver response headers or body in time."""


class UpstreamHTTPError(ConnectorError):
    def __init__(self, status_code):
        self.status_code = status_code
        super().__init__(f"Upstream HTTP {status_code}; no data removed")


def validate_base(url):
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        raise ConnectorError("Invalid operator connector URL") from None
    if (
        p.scheme != "https"
        or not p.hostname
        or p.username
        or p.password
        or p.query
        or p.fragment
        or port == 0
    ):
        raise ConnectorError("Operator must configure a credential-free HTTPS base URL with a valid port")
    return p


def approved_base(url, allow_private=False, *, proxy_dns=None):
    p = validate_base(url)
    try:
        literal = ipaddress.ip_address(p.hostname)
    except ValueError:
        literal = None
    if literal and not literal.is_global and not allow_private:
        raise ConnectorError("Private connector destinations require explicit operator approval")
    if proxy_dns is None:
        proxy_dns = settings.CONNECTOR_PROXY_DNS
    if proxy_dns:
        if p.hostname.lower() not in settings.CONNECTOR_ALLOWED_HOSTS:
            raise ConnectorError("Connector hostname is not explicitly approved by the operator")
        if not (os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")):
            raise ConnectorError("Proxy DNS mode requires an approved HTTPS proxy")
        # The operator's egress proxy performs DNS and enforces destination policy.
        return url.rstrip("/")
    try:
        addresses = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
    except OSError:
        raise ConnectorError("Connector DNS resolution failed") from None
    if not addresses or (
        not allow_private and any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses)
    ):
        raise ConnectorError("Private connector destinations require explicit operator approval")
    return url.rstrip("/")


@sensitive_variables()
def request_json(method, url, *, allow_list=False, deadline=None, **kwargs):
    try:
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            with client.stream(method, url, **kwargs) as response:
                if response.status_code >= 300:
                    raise UpstreamHTTPError(response.status_code)
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    if deadline is not None and time.monotonic() > deadline:
                        raise ResponseDeadlineExceeded("Connector response time budget exceeded")
                    size += len(chunk)
                    if size > 2_000_000:
                        raise ResponseTooLarge("Upstream response exceeds 2 MB limit")
                    chunks.append(chunk)
                data = json.loads(b"".join(chunks))
                if not isinstance(data, dict) and not (allow_list and isinstance(data, list)):
                    raise ConnectorError("Expected an upstream JSON object")
                return data
    except (httpx.HTTPError, ValueError, RecursionError) as exc:
        if isinstance(exc, httpx.ReadTimeout):
            error = UpstreamReadTimeout("Upstream response read timed out")
        else:
            error = ConnectorError("Connector transport or JSON failure; retry after checking service health")
        # Fixed categories only: never expose a URL, token, body or exception message.
        error.reason_code = (
            "timeout"
            if isinstance(exc, httpx.TimeoutException)
            else "transport"
            if isinstance(exc, httpx.HTTPError)
            else "invalid_json"
        )
        raise error from None
