"""Check the release Nginx templates using loopback only and a throwaway certificate."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import ipaddress
import os
import re
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

HERE = Path(__file__).resolve().parent
DIST = HERE.parents[1] / "toc-portal" / "dist"
HOST = "127.0.0.1"
CALLBACK = "/minidrama/payments/callbacks/wechat"


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def port() -> int:
    with socket.socket() as listener:
        listener.bind((HOST, 0))
        return listener.getsockname()[1]


def certificate(directory):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]), critical=False)
            .sign(key, hashes.SHA256()))
    (directory / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (directory / "private.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))


@contextmanager
def echo():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = self.rfile.read(int(self.headers.get("content-length", 0)))
            calls.append((self.path, self.headers, hashlib.sha256(body).digest()))
            status = 429 if self.path.startswith("/api/v1/payments/") else 200
            self.send_response(status)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"fixture-response")

        do_POST = do_GET

    with ThreadingHTTPServer((HOST, 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, calls
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def gateway(nginx, payment_port, api_port, console_port, tls_port=None, dist=DIST):
    """All three upstream ports belong to the local machine. Production secrets are never used."""
    binary = Path(shutil.which(str(nginx)) or nginx).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="star-gateway-") as temp:
        directory = Path(temp)
        (directory / "logs").mkdir()
        certificate(directory)
        tls = tls_port or port()
        workspace, edge = port(), port()
        check(len({tls, workspace, edge}) == 3, "Loopback port collision")
        template = (HERE / "api-nginx.conf.template").read_text(encoding="utf-8")
        main = (template.replace("listen 443 ssl;", f"listen {HOST}:{tls} ssl;")
                .replace("/etc/letsencrypt/live/api.richbest.cn/fullchain.pem", "cert.pem")
                .replace("/etc/letsencrypt/live/api.richbest.cn/privkey.pem", "private.pem")
                .replace("/var/log/nginx/access.log", "logs/access.log")
                .replace("${PAYMENT_ORIGIN}", f"{HOST}:{payment_port}")
                .replace("${PAYMENT_ORIGIN_HOST}", "payments.example.test")
                .replace("toc-workspace:8080", f"{HOST}:{workspace}")
                .replace("api:8000", f"{HOST}:{api_port}")
                .replace("console:3000", f"{HOST}:{console_port}"))
        callback = main.split(f"location = {CALLBACK} {{", 1)[1].split("location = /health", 1)[0]
        for setting in ("proxy_connect_timeout 5s;", "proxy_read_timeout 30s;", "proxy_send_timeout 30s;",
                        "proxy_next_upstream off;", "proxy_intercept_errors off;"):
            check(setting in callback, "callback " + setting)
        toc = ((HERE / "toc-workspace-nginx.conf").read_text(encoding="utf-8")
               .replace("listen 8080;", f"listen {HOST}:{workspace};")
               .replace("/usr/share/nginx/html", dist.resolve().as_posix()))
        compat = ((HERE / "nginx.conf").read_text(encoding="utf-8")
                  .replace("listen 8080;", f"listen {HOST}:{edge};")
                  .replace("api:8000", f"{HOST}:{api_port}"))
        conf = """daemon off;
master_process off;
pid logs/nginx.pid;
error_log logs/error.log error;
events { worker_connections 128; }
http {
    types { text/html html; text/plain txt; text/css css; application/javascript js; image/png png; image/svg+xml svg; video/mp4 mp4; text/xml xml; }
    client_body_temp_path client_temp;
    proxy_temp_path proxy_temp;
    fastcgi_temp_path fastcgi_temp;
    uwsgi_temp_path uwsgi_temp;
    scgi_temp_path scgi_temp;
""" + main + "\n" + toc + "\n" + compat + "\n}\n"
        check(all("listen " + HOST + ":" in line for line in conf.splitlines() if "listen " in line),
              "Local test servers must bind only to loopback")
        (directory / "test.conf").write_text(conf, encoding="utf-8")
        cmd = [str(binary), "-p", directory.as_posix() + "/", "-c", "test.conf"]
        kwargs = {"cwd": directory, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        subprocess.run([*cmd, "-t"], **kwargs, check=True)
        process = subprocess.Popen(cmd, **kwargs)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Nginx failed to start")
                try:
                    with socket.create_connection((HOST, tls), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("Nginx did not listen on loopback")
            yield tls, edge, directory
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def verify(nginx, origin):
    check((DIST / "app" / "index.html").is_file(), "Build toc-portal before running this check")
    with echo() as (mock, calls), gateway(nginx, mock, mock, mock) as (tls, edge, directory):
        context = ssl.create_default_context(cafile=str(directory / "cert.pem"))

        def request(path, method="GET", headers=None, body=None, status=200, compat=False):
            conn = (http.client.HTTPConnection(HOST, edge, timeout=8) if compat
                    else http.client.HTTPSConnection(HOST, tls, context=context, timeout=8))
            try:
                conn.request(method, path, body, headers or {})
                response = conn.getresponse()
                data = response.read()
                check(response.status == status, f"{path} returned HTTP {response.status}, expected {status}")
                return response.headers, data
            finally:
                conn.close()

        _, homepage = request("/?source=fixture")
        check(homepage == request("/workspace/")[1], "homepage alias")
        mcp_headers = {"Authorization": "Bearer loopback-header-only", "Cookie": "test=loopback-cookie-only",
                       "MCP-Protocol-Version": "2025-11-25", "Content-Type": "application/json"}
        for path in ("/mcp", "/oauth/register", "/oauth/token", "/oauth/revoke", "/oauth/authorize?state=fixture",
                     "/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource/mcp"):
            count = len(calls)
            method = "GET" if path.startswith(("/.well-known/", "/oauth/authorize")) else "POST"
            headers, reply = request(path, method, mcp_headers, b"{}")
            check(reply == b"fixture-response" and len(calls) == count + 1, "single MCP delivery")
            check(calls[-1][0] == path and not calls[-1][1].get("Cookie"), "MCP path and cookie isolation")
            check("no-store" in headers["Cache-Control"], "MCP caching")
            if path == "/mcp":
                check(calls[-1][1]["Authorization"] == mcp_headers["Authorization"], "MCP auth")
                check(calls[-1][1]["MCP-Protocol-Version"] == "2025-11-25", "MCP protocol version")
                check(calls[-1][2] == hashlib.sha256(b"{}").digest(), "MCP body")
        for path in ["/admin", "/health", "/api/auth/me", "/api/internal/auth/me", "/api/customer/auth/methods",
                     "/api/public/models", "/v1/models"]:
            headers, body = request(path, headers={"X-Real-IP": "192.0.2.5"})
            check(calls[-1][0] == path and body == b"fixture-response", "proxy " + path)
            check(calls[-1][1]["X-Real-IP"] == HOST, "real IP overwrite")
            if path.startswith(("/api/internal/", "/api/customer/")):
                check("no-store" in headers["Cache-Control"], "cached personal API")
            if path == "/admin":
                check("noindex" in headers["X-Robots-Tag"], "console indexing")
        template = (HERE / "api-nginx.conf.template").read_text(encoding="utf-8")
        verification_files = re.findall(
            r'location = (/(?:baidu_verify_|google)[\w-]+\.html) \{.*?return 200 "([^"]+)";',
            template, re.DOTALL,
        )
        check(len(verification_files) == 2, "public site verification routes")
        count = len(calls)
        for path, expected in verification_files:
            site = {"Host": "api.richbest.cn"}
            headers, body = request(path, headers=site)
            check(body == expected.encode() and headers["X-Robots-Tag"] == "noindex", "site verification content")
            request(path, "HEAD", site)
            request(path, "POST", site, status=405)
            request(path, headers={"Host": "unrelated.example.test"}, status=404)
        check(len(calls) == count, "site verification must not reach a backend")

        studio_headers = {"X-Studio-Key-Id": "loopback-key-id", "X-CSRF-Token": "loopback-header-only",
                          "Idempotency-Key": "loopback-job-id", "Content-Type": "application/json"}
        for path in ("/api/customer/studio/api/v3/contents/generations/tasks",
                     "/api/customer/studio/v1/images/generations", "/api/customer/studio/v1/chat/completions"):
            count = len(calls)
            headers, body = request(path, "POST", studio_headers, b"{}")
            check(calls[-1][0] == path and len(calls) == count + 1, "studio path and single delivery")
            check(body == b"fixture-response" and "no-store" in headers["Cache-Control"], "studio response")
            check(all(calls[-1][1][k] == v for k, v in studio_headers.items()), "studio headers")
        request("/health", compat=True)
        request("/v1/loopback-path-only?api_key=loopback-query-only",
                headers={"Authorization": "Bearer loopback-header-only"})
        request("/video/", status=404, compat=True)
        public = ["/", "/workspace/docs/", "/workspace/models/", "/workspace/studio/"]
        for path in public:
            headers, html = request(path)
            check(b"<h1>" in html and b"noindex" not in html and (origin + path).encode() in html, "SEO " + path)
            check(b"application/ld+json" in html, "structured data")
        # Only indexable model detail pages belong in the sitemap. The catalog
        # tests independently verify which models qualify for indexing.
        for page in sorted((DIST / "model-pages").glob("*.html")):
            path = "/workspace/models/" + page.stem
            headers, html = request(path)
            check(html == page.read_bytes(), "model page routing " + path)
            check(f'<link rel="canonical" href="{origin}{path}"'.encode() in html, "canonical " + path)
            if b'<meta name="robots" content="index, follow"' in html:
                public.append(path)
            else:
                check(b'<meta name="robots" content="noindex, follow"' in html, "robots " + path)
        request("/workspace/models", status=308)
        request("/workspace/docs", status=308)
        request("/workspace/studio", status=308)
        request("/workspace/studio/tools/missing.js", status=404)
        request("/workspace/studio/unknown", status=404)
        if (DIST / "studio/tools/index.html").is_file():
            redirect, _ = request("/workspace/studio/tools?view=tasks", status=308)
            check(redirect["Location"].endswith("/workspace/studio/tools/?view=tasks"), "studio view")
            headers, html = request("/workspace/studio/tools/?view=tasks")
            check(b"noindex" in html and b"/workspace/studio/tools/assets/" in html, "studio tools base")
            check("no-store" in headers["Cache-Control"] and "noindex" in headers["X-Robots-Tag"], "tools cache")
            headers, icon = request("/workspace/studio/tools/star-proxy.svg")
            check(headers["Content-Type"] == "image/svg+xml" and b"<svg" in icon, "studio icon")
        request("/workspace/assets/showcase/missing.mp4", status=404)
        for path in ["/workspace/app/", "/workspace/reset-password?token=loopback-query-only"]:
            headers, html = request(path)
            check(b"noindex" in html and "noindex" in headers["X-Robots-Tag"], "private indexing")
            check("no-store" in headers["Cache-Control"] and headers["Referrer-Policy"] == "no-referrer", "private headers")
            check(headers["X-Frame-Options"] == "DENY", "prevent consent clickjacking")
        check((origin + "/sitemap.xml").encode() in request("/robots.txt")[1], "robots.txt")
        sitemap = ElementTree.fromstring(request("/sitemap.xml")[1])
        check(sorted(el.text for el in sitemap.findall(".//{*}loc")) == sorted(origin + path for path in public), "sitemap")
        asset = next((DIST / "assets").glob("*.js"))
        headers, data = request("/workspace/assets/" + asset.name)
        check(data == asset.read_bytes() and "immutable" in headers["Cache-Control"], "asset routing")

        before = len(calls)
        for method in ("GET", "HEAD", "OPTIONS", "PUT", "DELETE"):
            request(CALLBACK, method=method, status=405)
        check(len(calls) == before, "unintended upstream call")
        sent = {f"Wechatpay-{field}": "local-test-" + field for field in ("Timestamp", "Nonce", "Signature", "Serial")}
        sent["Content-Type"] = "application/json; charset=utf-8"
        body = b'{\n "event": "local-fixture", "value": "a+b%20" \n}\n'
        query = "?a=one%20two&b=1&b=2"
        _, result = request(CALLBACK + query, "POST", sent, body, 429)
        path, received, digest = calls[-1]
        check(path == "/api/v1/payments/callbacks/wechat" + query and len(calls) == before + 1, "callback path or retry")
        check(result == b"fixture-response" and digest == hashlib.sha256(body).digest(), "callback bytes")
        check(all(received[k] == v for k, v in sent.items()), "callback headers")
        check(received["Host"] == "payments.example.test" and received["X-Forwarded-Proto"] == "https", "callback upstream")
        logs = (directory / "logs" / "access.log").read_bytes()
        check(b"service=relay" in logs and CALLBACK.encode() in logs, "separate access logs")
        check(all(marker not in logs for marker in [
            b"loopback-path-only", b"loopback-header-only", b"loopback-query-only", b"local-test-", b"local-fixture",
            b"loopback-key-id", b"loopback-job-id", b"loopback-cookie-only", b"state=fixture"
        ]), "sensitive logs")
    print("本机 HTTPS 网关、公开与私有页面、站点地图、API、模拟支付回调均已通过")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nginx", default="nginx", help="Nginx 1.27+ binary")
    parser.add_argument("--origin", default="https://api.richbest.cn", help="Expected canonical origin, never contacted")
    args = parser.parse_args()
    verify(args.nginx, args.origin.rstrip("/"))
