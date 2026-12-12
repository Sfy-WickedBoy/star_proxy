import io
import socket
import time
import concurrent.futures

import pytest

from app import platform_media_fetch as fetch


def _address(ip):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr = (ip, 443, 0, 0) if family == socket.AF_INET6 else (ip, 443)
    return family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "100.64.0.1", "::1", "::ffff:127.0.0.1", "2002:0a00:0001::"])
def test_dns_rejects_private_and_tunneled_addresses(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [_address(ip)])
    with pytest.raises(fetch.MediaFetchError, match="不可访问"):
        fetch._resolve("example.test", time.monotonic() + 5)


def test_dns_rejects_mixed_public_private_and_preserves_pinned_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [_address("8.8.8.8"), _address("127.0.0.1")])
    with pytest.raises(fetch.MediaFetchError):
        fetch._resolve("example.test", time.monotonic() + 5)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [_address("8.8.8.8")])
    assert fetch._resolve("example.test", time.monotonic() + 5)[0][3] == ("8.8.8.8", 443)


@pytest.mark.parametrize("address", ["2002:0808:0808::1", "2001:0000:4136:e378:8000:63bf:3fff:fdd2", "::ffff:127.0.0.1"])
def test_dns_defensively_rejects_ipv6_transition_and_private_mapped_addresses(monkeypatch, address):
    import ipaddress

    class PublicClassifiedIPv6(ipaddress.IPv6Address):
        @property
        def is_global(self): return True
        @property
        def is_multicast(self): return False
        @property
        def is_reserved(self): return False
        @property
        def is_loopback(self): return False
        @property
        def is_link_local(self): return False
        @property
        def is_unspecified(self): return False

    monkeypatch.setattr(fetch.ipaddress, "ip_address", lambda _: PublicClassifiedIPv6(address))
    family, socktype = socket.AF_INET6, socket.SOCK_STREAM
    result = [(family, socktype, socket.IPPROTO_TCP, "", (address, 443, 0, 0))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: result)
    with pytest.raises(fetch.MediaFetchError, match="不可访问"):
        fetch._resolve("example.test", time.monotonic() + 5)


@pytest.mark.parametrize("url", ["http://example.test/a", "https://user:secret@example.test/a",
                                  "https://example.test:8443/a", "https://example.test/a#fragment",
                                  "https://example.test/a\r\nInjected: x"])
def test_invalid_target_never_exposes_url(url):
    with pytest.raises(fetch.MediaFetchError) as error:
        fetch._target(url)
    assert url not in str(error.value)


def test_target_normalizes_idna_and_quotes_path_and_query():
    assert fetch._target("https://bücher.example/a b?q=x y") == (
        "xn--bcher-kva.example", "/a%20b?q=x%20y",
    )
    for value in (None, "", "https://example.test:abc/a", "https://exa%mple.test/a", "https://x.test/" + "a" * 8190):
        with pytest.raises(fetch.MediaFetchError):
            fetch._target(value)


def test_host_allowlist_matches_exact_and_bounded_wildcard_hosts():
    allowed = frozenset({"EXAMPLE.test.", "*.cdn.example.test"})
    assert fetch._host_allowed("example.test", allowed)
    assert fetch._host_allowed("a.cdn.example.test", allowed)
    assert not fetch._host_allowed("cdn.example.test", allowed)
    assert not fetch._host_allowed("example.test.attacker", allowed)


def test_dns_rejects_empty_malformed_and_non_stream_results(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [])
    with pytest.raises(fetch.MediaFetchError, match="解析失败"):
        fetch._resolve("empty.test", time.monotonic() + 5)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("not-ip", 443))])
    with pytest.raises(fetch.MediaFetchError, match="结果无效"):
        fetch._resolve("bad.test", time.monotonic() + 5)


def test_dns_reports_busy_submit_and_lookup_failures(monkeypatch):
    class BusySlots:
        def acquire(self, blocking=False): return False

    monkeypatch.setattr(fetch, "_DNS_SLOTS", BusySlots())
    with pytest.raises(fetch.MediaFetchError, match="繁忙"):
        fetch._resolve("busy.test", time.monotonic() + 5)

    class Slots:
        released = 0
        def acquire(self, blocking=False): return True
        def release(self): self.released += 1

    slots = Slots()
    monkeypatch.setattr(fetch, "_DNS_SLOTS", slots)

    class BrokenPool:
        def submit(self, *args): raise RuntimeError("private")

    monkeypatch.setattr(fetch, "_DNS_POOL", BrokenPool())
    with pytest.raises(fetch.MediaFetchError, match="解析失败"):
        fetch._resolve("submit.test", time.monotonic() + 5)
    assert slots.released == 1

    class FailedFuture:
        def add_done_callback(self, callback): callback(self)
        def result(self, timeout): raise socket.gaierror("private")

    class FailedPool:
        def submit(self, *args): return FailedFuture()

    monkeypatch.setattr(fetch, "_DNS_POOL", FailedPool())
    with pytest.raises(fetch.MediaFetchError, match="解析失败") as error:
        fetch._resolve("lookup.test", time.monotonic() + 5)
    assert "private" not in str(error.value)
    assert slots.released == 2


def test_remaining_deadline_rejects_expired_timeout(monkeypatch):
    monkeypatch.setattr(fetch.time, "monotonic", lambda: 20)
    with pytest.raises(fetch.MediaFetchError, match="超时"):
        fetch._remaining(20)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", ("8.8.8.8", 443))])
    with pytest.raises(fetch.MediaFetchError, match="结果无效"):
        fetch._resolve("bad.test", time.monotonic() + 5)


def test_connect_uses_verified_socket_address_and_original_tls_hostname(monkeypatch):
    calls = []

    class RawSocket:
        def settimeout(self, timeout): calls.append(("timeout", timeout))
        def connect(self, address): calls.append(("connect", address))
        def close(self): calls.append(("close",))

    def wrap_socket(raw, server_hostname):
        calls.append(("tls", server_hostname))
        return raw

    context = fetch.ssl.create_default_context()
    monkeypatch.setattr(context, "wrap_socket", wrap_socket)
    monkeypatch.setattr(socket, "socket", lambda *args: RawSocket())
    monkeypatch.setattr(fetch.ssl, "create_default_context", lambda: context)
    connection = fetch._PinnedConnection("media.example", (socket.AF_INET, socket.SOCK_STREAM,
                                        socket.IPPROTO_TCP, ("8.8.8.8", 443)), time.monotonic() + 5)
    connection.connect()
    assert ("connect", ("8.8.8.8", 443)) in calls
    assert ("tls", "media.example") in calls


def test_pinned_connection_closes_raw_socket_when_connect_fails(monkeypatch):
    calls = []

    class RawSocket:
        def settimeout(self, timeout): pass
        def connect(self, address): raise OSError("private error")
        def close(self): calls.append("closed")

    monkeypatch.setattr(socket, "socket", lambda *args: RawSocket())
    connection = fetch._PinnedConnection("media.example", (socket.AF_INET, socket.SOCK_STREAM,
                                        socket.IPPROTO_TCP, ("8.8.8.8", 443)), time.monotonic() + 5)
    with pytest.raises(OSError):
        connection.connect()
    assert calls == ["closed"]


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"media"):
        self.status = status
        self.headers = headers or {"Content-Type": "video/mp4"}
        self.body = io.BytesIO(body)

    def getheader(self, name):
        return self.headers.get(name)

    def read1(self, size):
        return self.body.read(size)


def test_redirect_is_rechecked_and_media_is_bounded(monkeypatch):
    hosts = []
    responses = iter([FakeResponse(302, {"Location": "https://second.test/file?secret=abc"}),
                      FakeResponse(200, {"Content-Type": "video/mp4", "Content-Length": "5"}, b"media")])
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: hosts.append(host) or ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return next(responses)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    result = io.BytesIO()
    metadata = {}
    assert fetch.fetch_media("https://first.test/file", result, max_bytes=10,
                             response_metadata=metadata) == 5
    assert result.getvalue() == b"media"
    assert metadata == {"content_type": "video/mp4"}
    assert hosts == ["first.test", "second.test"]


def test_redirect_to_private_address_is_rejected_before_connecting(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *args: [
        _address("8.8.8.8" if host == "public.test" else "127.0.0.1")
    ])
    connections = []

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): connections.append(host)
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(302, {"Location": "https://127.0.0.1/private"})
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="不可访问"):
        fetch.fetch_media("https://public.test/video", io.BytesIO())
    assert connections == ["public.test"]


def test_output_host_allowlist_applies_to_each_redirect(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])
    connections = []

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): connections.append(host)
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(302, {"Location": "https://other.test/file"})
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="允许列表"):
        fetch.fetch_media("https://allowed.test/file", io.BytesIO(), allowed_hosts=frozenset({"allowed.test"}))
    assert connections == ["allowed.test"]


def test_provider_output_host_wildcard_is_label_bounded_and_rechecked(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])
    connections = []

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): connections.append(host)
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(302, {"Location": "https://cdn.elsewhere.test/file"})
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="允许列表"):
        fetch.fetch_media("https://arkdocs.tos-cn-beijing.volces.com/result.mp4", io.BytesIO(),
                          allowed_hosts=frozenset({"*.volces.com"}))
    assert connections == ["arkdocs.tos-cn-beijing.volces.com"]
    assert not fetch._host_allowed("volces.com", frozenset({"*.volces.com"}))
    assert not fetch._host_allowed("examplevolces.com", frozenset({"*.volces.com"}))


@pytest.mark.parametrize("headers,body", [
    ({"Content-Type": "text/html"}, b"hello"),
    ({"Content-Type": "video/mp4", "Content-Length": "11"}, b"media"),
    ({"Content-Type": "video/mp4", "Content-Encoding": "gzip"}, b"media"),
    ({"Content-Type": "video/mp4", "Content-Length": "9"}, b"media"),
    ({"Content-Type": "video/mp4"}, b"a" * 11),
])
def test_invalid_response_fails_without_guessing_length(monkeypatch, headers, body):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(200, headers, body)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError):
        fetch.fetch_media("https://example.test/result?secret=abc", io.BytesIO(), max_bytes=10)


@pytest.mark.parametrize("headers,body", [
    ({"Content-Type": "image/png"}, b"image"),
    ({"Content-Type": "video/mp4", "Content-Length": "zero"}, b"media"),
    ({"Content-Type": "video/mp4", "Content-Length": "0"}, b"media"),
])
def test_fetch_rejects_image_and_invalid_lengths(monkeypatch, headers, body):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(200, headers, body)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError):
        fetch.fetch_media("https://example.test/result", io.BytesIO())


def test_fetch_reports_network_failure_and_partial_read_as_failures(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class BrokenConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): raise OSError("private transport detail")
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", BrokenConnection)
    with pytest.raises(fetch.MediaFetchError, match="连接失败") as error:
        fetch.fetch_media("https://example.test/result", io.BytesIO())
    assert "private transport detail" not in str(error.value)


def test_fetch_rejects_bad_arguments_status_and_redirect_without_location(monkeypatch):
    with pytest.raises(fetch.MediaFetchError, match="参数无效"):
        fetch.fetch_media("https://example.test/a", io.BytesIO(), max_redirects=-1)
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    FakeConnection.getresponse = lambda self: FakeResponse(503, {"Content-Type": "video/mp4"}, b"no")
    with pytest.raises(fetch.MediaFetchError, match="来源不可用"):
        fetch.fetch_media("https://example.test/a", io.BytesIO())
    FakeConnection.getresponse = lambda self: FakeResponse(302, {}, b"")
    with pytest.raises(fetch.MediaFetchError, match="重定向无效"):
        fetch.fetch_media("https://example.test/a", io.BytesIO())


def test_successful_fetch_and_stream_update_socket_timeouts(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])
    timeouts = []

    class FakeSocket:
        def settimeout(self, value): timeouts.append(value)

    class FakeConnection:
        def __init__(self, host, address, deadline): self.sock = FakeSocket()
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(200, {"Content-Type": "video/mp4", "Content-Length": "5"}, b"media")
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    destination = io.BytesIO()
    assert fetch.fetch_media("https://example.test/a", destination) == 5
    stream = fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset({"example.test"}))
    try:
        assert b"".join(stream.iter_chunks()) == b"media"
    finally:
        stream.close()
    assert len(timeouts) >= 3 and all(value > 0 for value in timeouts)

    class PartialResponse(FakeResponse):
        def __init__(self): self.status, self.headers, self.calls = 200, {"Content-Type": "video/mp4"}, 0
        def read1(self, size):
            self.calls += 1
            if self.calls == 1: return b"part"
            raise OSError("private transport detail")

    class PartialConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return PartialResponse()
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", PartialConnection)
    with pytest.raises(fetch.MediaFetchError, match="读取中断") as error:
        fetch.fetch_media("https://example.test/result", io.BytesIO())
    assert "private transport detail" not in str(error.value)


def test_open_media_stream_rejects_invalid_parameters_and_response(monkeypatch):
    with pytest.raises(fetch.MediaFetchError, match="参数无效"):
        fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset(), max_bytes=0)
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(404, {"Content-Type": "text/html"}, b"no")
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="不可用"):
        fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset({"example.test"}))


@pytest.mark.parametrize("headers,body,max_bytes", [
    ({"Content-Type": "text/html"}, b"body", 10),
    ({"Content-Type": "image/png", "Content-Encoding": "gzip"}, b"body", 10),
    ({"Content-Type": "image/png", "Content-Length": "bad"}, b"body", 10),
    ({"Content-Type": "image/png", "Content-Length": "4"}, b"body", 3),
    ({"Content-Type": "image/png"}, b"", 10),
    ({"Content-Type": "image/png"}, b"large", 3),
])
def test_open_media_stream_rejects_unsupported_and_unbounded_responses(monkeypatch, headers, body, max_bytes):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        def __init__(self, host, address, deadline): self.sock = None
        def request(self, *args, **kwargs): pass
        def getresponse(self): return FakeResponse(200, headers, body)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError):
        fetch.open_media_stream("https://example.test/media", allowed_hosts=frozenset({"example.test"}),
                                max_bytes=max_bytes)


def test_open_media_stream_fails_on_empty_resolution_or_transport_error(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: [])
    with pytest.raises(fetch.MediaFetchError, match="连接失败"):
        fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset({"example.test"}))
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class BrokenConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): raise OSError("private network detail")
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", BrokenConnection)
    with pytest.raises(fetch.MediaFetchError, match="连接失败") as error:
        fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset({"example.test"}))
    assert "private network detail" not in str(error.value)


def test_open_media_stream_rejects_redirect_without_location_and_expired_body(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])
    responses = iter([FakeResponse(302, {}), FakeResponse(200, {"Content-Type": "image/png", "Content-Length": "4"}, b"png!")])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return next(responses)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="重定向无效"):
        fetch.open_media_stream("https://example.test/a", allowed_hosts=frozenset({"example.test"}))

    stream = fetch.MediaStream(FakeConnection("example.test", "pinned", time.monotonic() + 10),
                               FakeResponse(body=b"x"), "image/png", 3, time.monotonic() + 10, 10, b"x")
    with pytest.raises(fetch.MediaFetchError, match="内容不完整"):
        list(stream.iter_chunks())

    oversized = fetch.MediaStream(FakeConnection("example.test", "pinned", time.monotonic() + 10),
                                  FakeResponse(body=b"x"), "image/png", None, time.monotonic() + 10, 1, b"xx")
    with pytest.raises(fetch.MediaFetchError, match="大小"):
        list(oversized.iter_chunks())


def test_open_media_stream_returns_bounded_image_chunks(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self):
            return FakeResponse(200, {"Content-Type": "image/png", "Content-Length": "4"}, b"png!")
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    stream = fetch.open_media_stream(
        "https://aigc-image.cos.myqcloud.com/result.png",
        allowed_hosts=frozenset({"aigc-image.cos.myqcloud.com"}),
    )
    try:
        assert stream.content_type == "image/png"
        assert stream.content_length == 4
        assert b"".join(stream.iter_chunks()) == b"png!"
    finally:
        stream.close()


def test_open_media_stream_rechecks_redirect_allowlist(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host, deadline: ["pinned"])
    responses = iter([
        FakeResponse(302, {"Location": "https://other.example/result.png"}),
    ])
    connections = []

    class FakeConnection:
        sock = None
        def __init__(self, host, address, deadline): connections.append(host)
        def request(self, *args, **kwargs): pass
        def getresponse(self): return next(responses)
        def close(self): pass

    monkeypatch.setattr(fetch, "_PinnedConnection", FakeConnection)
    with pytest.raises(fetch.MediaFetchError, match="允许列表"):
        fetch.open_media_stream(
            "https://aigc-image.cos.myqcloud.com/result.png",
            allowed_hosts=frozenset({"aigc-image.cos.myqcloud.com"}),
        )
    assert connections == ["aigc-image.cos.myqcloud.com"]
