"""The SSRF-safe fetcher, with a fake DNS resolver and an in-process transport: no real network."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest

from app.data import url_fetch
from app.data.url_fetch import UrlRefusedError, check_url, fetch, is_public_address

PUBLIC_IP = "93.184.216.34"
DNS = {
    "example.com": [PUBLIC_IP],
    "www.rbi.org.in": ["104.18.1.1"],
    "v6.example.com": ["2606:2800:220:1:248:1893:25c8:1946"],
    "internal.example.com": ["10.0.0.5"],
    "mixed.example.com": [PUBLIC_IP, "127.0.0.1"],
    "metadata.example.com": ["169.254.169.254"],
}


def resolver(host: str, _port: int) -> list[str]:
    if host in DNS:
        return DNS[host]
    try:  # IP literals resolve to themselves, like getaddrinfo
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        return []


def client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def refused(url: str, handler: Callable[[httpx.Request], httpx.Response] | None = None) -> str:
    with pytest.raises(UrlRefusedError) as info:
        fetch(url, client=client(handler or (lambda _r: httpx.Response(200))), resolver=resolver)
    return info.value.code


# ---------- refusals before any request ----------


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("http://127.0.0.1", "private_address"),
        ("http://127.0.0.1:8000/admin", "private_address"),
        ("http://169.254.169.254/latest/meta-data", "private_address"),
        ("http://metadata.example.com/", "private_address"),
        ("http://internal.example.com/", "private_address"),
        ("http://mixed.example.com/", "private_address"),
        ("http://[::1]/", "private_address"),
        ("http://[::ffff:127.0.0.1]/", "private_address"),
        ("http://0.0.0.0/", "private_address"),
        ("file:///etc/passwd", "bad_scheme"),
        ("ftp://example.com/x", "bad_scheme"),
        ("gopher://example.com/", "bad_scheme"),
        ("http://user:pw@example.com/", "bad_url"),
        ("http:///nohost", "bad_url"),
        ("http://example.com:99999/", "bad_url"),
        ("http://nowhere.invalid/", "dns_failed"),
    ],
)
def test_refuses_unsafe_urls_without_sending_a_request(url: str, code: str) -> None:
    def never(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request may be sent")

    assert refused(url, never) == code


def test_is_public_address() -> None:
    assert is_public_address(PUBLIC_IP)
    for addr in ("10.1.2.3", "192.168.1.1", "172.16.0.1", "169.254.169.254", "224.0.0.1", "::1", "fe80::1%en0", "junk"):
        assert not is_public_address(addr)


# ---------- the request itself ----------


def test_fetches_a_public_page_pinned_to_the_checked_ip() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, content=b"<p>hello</p>")

    page = fetch("https://example.com/news?id=1#frag", client=client(handler), resolver=resolver)
    assert (page.url, page.status, page.content_type, page.text()) == (
        "https://example.com/news?id=1",
        200,
        "text/html",
        "<p>hello</p>",
    )
    request = seen[0]
    assert request.url.host == PUBLIC_IP
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"


def test_ipv6_and_custom_ports_are_pinned_correctly() -> None:
    target = check_url("http://v6.example.com:8080/a", resolver)
    assert target.pinned_url() == "http://[2606:2800:220:1:248:1893:25c8:1946]:8080/a"
    assert target.host_header() == "v6.example.com:8080"
    assert check_url("https://example.com", resolver).pinned_url() == f"https://{PUBLIC_IP}/"


def test_follows_a_safe_relative_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, content=b"moved here")

    page = fetch("https://example.com/old", client=client(handler), resolver=resolver)
    assert page.url == "https://example.com/new"
    assert page.body == b"moved here"


def test_refuses_a_redirect_to_a_private_address() -> None:
    assert refused(
        "https://example.com/", lambda _r: httpx.Response(302, headers={"location": "http://127.0.0.1/"})
    ) == ("private_address")
    assert refused(
        "https://example.com/", lambda _r: httpx.Response(307, headers={"location": "http://169.254.169.254/"})
    ) == ("private_address")


def test_refuses_a_redirect_to_another_scheme() -> None:
    assert refused(
        "https://example.com/", lambda _r: httpx.Response(302, headers={"location": "file:///etc/passwd"})
    ) == ("bad_scheme")


def test_stops_after_three_redirects() -> None:
    hops: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hops.append(request.url.path)
        return httpx.Response(302, headers={"location": f"/hop{len(hops)}"})

    assert refused("https://example.com/start", handler) == "too_many_redirects"
    assert len(hops) == url_fetch.MAX_REDIRECTS + 1


def test_redirect_without_location_is_refused() -> None:
    assert refused("https://example.com/", lambda _r: httpx.Response(302)) == "bad_redirect"


def test_refuses_a_body_declared_too_large() -> None:
    big = httpx.Response(200, headers={"content-length": str(url_fetch.MAX_BYTES + 1)}, content=b"x")
    assert refused("https://example.com/", lambda _r: big) == "too_large"


def test_refuses_a_streamed_body_that_grows_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_fetch, "MAX_BYTES", 10)

    def chunks() -> Iterator[bytes]:
        yield b"a" * 8
        yield b"b" * 8

    assert refused("https://example.com/", lambda _r: httpx.Response(200, content=chunks())) == "too_large"


def test_timeouts_and_network_errors_are_refusals() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    assert refused("https://example.com/", slow) == "timeout"
    assert refused("https://example.com/", down) == "unreachable"


def test_the_overall_deadline_applies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_fetch, "TIMEOUT_S", -1.0)
    assert refused("https://example.com/") == "timeout"


def test_the_deadline_is_checked_while_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([0.0, 1.0, 100.0, 100.0])
    monkeypatch.setattr("app.data.url_fetch.time.monotonic", lambda: next(clock))
    assert refused("https://example.com/", lambda _r: httpx.Response(200, content=b"data")) == "timeout"


def test_own_client_is_created_and_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    real_client = httpx.Client
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, content=b"ok"))

    def fake_client(**kwargs: Any) -> httpx.Client:
        return real_client(transport=transport, **kwargs)

    monkeypatch.setattr("app.data.url_fetch.httpx.Client", fake_client)
    assert fetch("https://example.com/", resolver=resolver).body == b"ok"


# ---------- the system resolver ----------


def test_system_resolver_returns_every_address(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, 443)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 443, 0, 0)),
    ]
    monkeypatch.setattr("app.data.url_fetch.socket.getaddrinfo", lambda *_a, **_k: infos)
    assert url_fetch.system_resolver("example.com", 443) == [PUBLIC_IP, "::1"]
    with pytest.raises(UrlRefusedError):  # one private address among them is enough to refuse
        check_url("https://example.com/")


def test_system_resolver_failure_is_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_a: object, **_k: object) -> list[object]:
        raise socket.gaierror("no such host")

    monkeypatch.setattr("app.data.url_fetch.socket.getaddrinfo", fail)
    with pytest.raises(UrlRefusedError) as info:
        url_fetch.system_resolver("nowhere.example", 80)
    assert info.value.code == "dns_failed"
    assert info.value.message == "Could not find that website."
