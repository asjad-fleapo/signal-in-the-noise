"""A safe fetcher for links that come from users or feed items (trust-and-injection.md §2.2, "Must not get wrong").

Every rule here exists because the URL is untrusted:
- Only `http` and `https`, no user:password part.
- The host is resolved once and every address must be public: private, loopback, link-local (169.254.x,
  the cloud metadata address), multicast and reserved addresses are refused. The connection then goes
  to that checked IP (the TLS name and Host header stay the real host), so DNS cannot change between
  the check and the request.
- Redirects are followed by hand, at most 3, and each new location is checked again from scratch.
- The body is streamed and cut off at 2 MB; the whole fetch has a 6 s deadline.

The caller gets bytes and a content type to hand to the injection scanner; nothing is rendered or run.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.data.fetch import USER_AGENT

MAX_BYTES = 2_000_000
TIMEOUT_S = 6.0
MAX_REDIRECTS = 3
ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_PORTS = {"http": 80, "https": 443}
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})

Resolver = Callable[[str, int], list[str]]


class UrlRefusedError(Exception):
    """The link was not fetched, or the fetch was stopped. `code` is stable; `message` is a plain sentence."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Fetched:
    """A fetched page: the final URL after redirects, status, content type and the (capped) body."""

    url: str
    status: int
    content_type: str
    body: bytes

    def text(self) -> str:
        """The body as text (UTF-8, undecodable bytes replaced)."""
        return self.body.decode("utf-8", errors="replace")


def system_resolver(host: str, port: int) -> list[str]:
    """Every address `host` resolves to (IPv4 and IPv6)."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise UrlRefusedError("dns_failed", "Could not find that website.") from exc
    return [str(info[4][0]) for info in infos]


def is_public_address(address: str) -> bool:
    """True only for a globally routable unicast address (IPv4-mapped IPv6 is checked as IPv4)."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


@dataclass(frozen=True)
class Target:
    """A checked URL: where to connect (a public IP) and the names to present (Host header, TLS name)."""

    url: str
    host: str
    ip: str
    port: int

    def pinned_url(self) -> str:
        """The URL with the host replaced by the checked IP, so the request cannot be re-resolved elsewhere."""
        parts = urlsplit(self.url)
        ip_host = f"[{self.ip}]" if ":" in self.ip else self.ip
        default = DEFAULT_PORTS[parts.scheme]
        netloc = ip_host if self.port == default else f"{ip_host}:{self.port}"
        return urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))

    def host_header(self) -> str:
        """The Host header value (with the port when it is not the scheme's default)."""
        default = DEFAULT_PORTS[urlsplit(self.url).scheme]
        return self.host if self.port == default else f"{self.host}:{self.port}"


def check_url(url: str, resolver: Resolver = system_resolver) -> Target:
    """Validate scheme and host, resolve it, and refuse unless every address is public."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError as exc:
        raise UrlRefusedError("bad_url", "That link is not a valid web address.") from exc
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UrlRefusedError("bad_scheme", "Only http and https links can be checked.")
    if parts.username or parts.password:
        raise UrlRefusedError("bad_url", "Links with a user name or password are not opened.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UrlRefusedError("bad_url", "That link has no website name.")
    port = port or DEFAULT_PORTS[scheme]
    addresses = resolver(host, port)
    if not addresses:
        raise UrlRefusedError("dns_failed", "Could not find that website.")
    if not all(is_public_address(a) for a in addresses):
        raise UrlRefusedError("private_address", "That link points inside a private network, so we did not open it.")
    clean = urlunsplit((scheme, parts.netloc.lower(), parts.path, parts.query, ""))
    return Target(url=clean, host=host, ip=addresses[0], port=port)


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise UrlRefusedError("timeout", "The website took too long to answer.")
    return left


def _read_capped(response: httpx.Response, deadline: float) -> bytes:
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BYTES:
        raise UrlRefusedError("too_large", "That page is too large to check safely.")
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > MAX_BYTES:
            raise UrlRefusedError("too_large", "That page is too large to check safely.")
        chunks.append(chunk)
        _remaining(deadline)
    return b"".join(chunks)


def fetch(url: str, *, client: httpx.Client | None = None, resolver: Resolver = system_resolver) -> Fetched:
    """GET an untrusted URL under every rule in the module docstring. Raises `UrlRefusedError` on any refusal."""
    deadline = time.monotonic() + TIMEOUT_S
    own = client is None
    http = client or httpx.Client(follow_redirects=False, headers={"User-Agent": USER_AGENT})
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            target = check_url(current, resolver)
            request = http.build_request(
                "GET",
                target.pinned_url(),
                headers={"Host": target.host_header(), "User-Agent": USER_AGENT},
                extensions={"sni_hostname": target.host},
                timeout=_remaining(deadline),
            )
            try:
                response = http.send(request, stream=True, follow_redirects=False)
            except httpx.TimeoutException as exc:
                raise UrlRefusedError("timeout", "The website took too long to answer.") from exc
            except httpx.HTTPError as exc:
                raise UrlRefusedError("unreachable", "Could not open the link.") from exc
            try:
                if response.status_code in REDIRECT_CODES:
                    location = response.headers.get("location")
                    if not location:
                        raise UrlRefusedError("bad_redirect", "The website sent us nowhere.")
                    current = urljoin(target.url, location)
                    continue
                body = _read_capped(response, deadline)
                return Fetched(
                    url=target.url,
                    status=response.status_code,
                    content_type=response.headers.get("content-type", "").split(";", 1)[0].strip().lower(),
                    body=body,
                )
            finally:
                response.close()
        raise UrlRefusedError("too_many_redirects", "The link redirected too many times.")
    finally:
        if own:
            http.close()
