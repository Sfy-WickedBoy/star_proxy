"""End-to-end smoke test with the built console, Nginx, FastAPI, SQLite and in-memory delivery."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pyotp
import uvicorn

from local_demo import HOST, MODEL, ROOT, application, build, console, loopback_only
from demo_ark import OWNERS, PROJECT as DIRECT_PROJECT, RESOURCE, TEMPLATE
from demo_storage import demo_storage

DEPLOY = ROOT / "deploy" / "volcengine"
sys.path.insert(0, str(DEPLOY))
from verify_gateway_local import check, echo, gateway, port  # noqa: E402


@contextmanager
def api_server(app, api_port):
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=api_port, proxy_headers=False,
                                          access_log=False, log_level="warning"))
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        for _ in range(400):
            if server.started:
                break
            if not worker.is_alive():
                raise RuntimeError("本机 API 进程已退出")
            time.sleep(0.1)
        else:
            raise RuntimeError("本机 API 未正常启动")
        yield
    finally:
        server.should_exit = True
        worker.join(timeout=30)
        check(not worker.is_alive(), "API shutdown")


@contextmanager
def environment(nginx):
    with tempfile.TemporaryDirectory(prefix="star-proxy-check-") as temp, console() as console_port:
        api, tls = port(), port()
        origin = f"https://{HOST}:{tls}" if nginx else f"http://{HOST}:{api}"
        mailbox = {}
        previous = os.getcwd()
        try:
            os.chdir(temp)
            app = application(Path(temp), origin, console_port, mailbox.__setitem__, https_proxy=bool(nginx))
            if not nginx:
                with api_server(app, api):
                    yield origin, None, mailbox, app
                return
            with api_server(app, api), echo() as (mock, calls), gateway(nginx, mock, api, console_port, tls) as (_, _, conf):
                yield origin, conf / "cert.pem", mailbox, app
                check(not calls, "No payment requests expected")
        finally:
            os.chdir(previous)


def send(client, path, body=None, *, status=200, method=None, csrf=None, bearer=None):
    headers = {}
    if csrf:
        headers["X-CSRF-Token"] = csrf
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    response = client.request(method or ("POST" if body is not None else "GET"), path, json=body, headers=headers)
    check(response.status_code == status, f"{path} HTTP {response.status_code}, expected {status}")
    if path.startswith(("/api/customer/", "/api/internal/")):
        check("no-store" in response.headers.get("cache-control", ""), "private cache")
    return response.json()


def verify_onboarding(owner, operator, owner_token, operator_token, owner_password, operator_password, totp):
    """Exercise the downloadable template against the isolated IAM and Ark simulators."""
    base = "/api/internal/onboarding"
    spec = json.loads((ROOT / "app/customer-onboarding.example.json").read_text(encoding="utf-8"))
    preview = send(owner, base + "/preview", spec, csrf=owner_token)["spec"]
    check(not send(owner, base)["orders"], "preview is read only")
    order = send(owner, base, preview, status=201, csrf=owner_token)["order"]
    path = base + "/" + order["id"]
    send(operator, path + "/project", {}, csrf=operator_token)
    # The setup timecode has already been consumed. Use the next timecode in the demo's verification window.
    code_time = int(time.time()) + totp.interval
    send(owner, path + "/channel", {
        "currentPassword": owner_password, "totpCode": totp.at(code_time),
    }, csrf=owner_token)
    auth = {"currentPassword": operator_password}
    blocked = send(operator, path + "/issue", auth, status=422, csrf=operator_token)
    check(blocked["error"]["code"] == "onboarding_ip_pending", "pending IP must block issuance")
    issue = {**auth, "access": {"mode": "allowlist", "allowedIps": [HOST]}}
    key = send(operator, path + "/issue", issue, csrf=operator_token)["secret"]
    send(operator, path + "/issue", issue, status=409, csrf=operator_token)
    check(key not in str(send(operator, base)) and key not in str(send(owner, base)), "one-time delivery")
    send(operator, "/v1/models", status=401)
    models = send(operator, "/v1/models", bearer=key)["data"]
    check([model["id"] for model in models] == spec["models"], "onboarded model permissions")
    reply = send(operator, "/v1/chat/completions", {
        "model": MODEL, "safety_identifier": "local-check", "messages": [{"role": "user", "content": "local"}],
    }, bearer=key)
    check(reply["choices"][0]["message"]["content"].startswith("本地模拟"), "onboarded mock channel")
    return code_time


def verify_cloud_batch(owner, csrf, password, totp, previous, preview):
    """Exercise the real background worker with the demo's two in-memory accounts."""
    # Wait for the next allowed OTP instead of disabling replay protection for the simulator.
    deadline = time.monotonic() + totp.interval + 2
    while int(time.time()) // totp.interval < previous // totp.interval:
        check(time.monotonic() < deadline, "demo OTP clock")
        time.sleep(0.2)
    cloud = "/api/internal/ark-cloud"
    receipt = send(owner, cloud + "/submit", {
        "batchId": preview["batchId"], "currentPassword": password, "confirmCloudChanges": True,
        "totpCode": totp.at(int(time.time()) + totp.interval),
    }, csrf=csrf, status=202)
    check(receipt["count"] == len(OWNERS) and not receipt["duplicate"], "accepted demo batch")
    deadline = time.monotonic() + 30
    while True:
        jobs = send(owner, cloud)["jobs"]
        if not any(job["state"] in ("queued", "running") for job in jobs):
            break
        check(time.monotonic() < deadline, "demo batch completion")
        time.sleep(0.25)
    check(len(jobs) == len(OWNERS) and {job["ownerId"] for job in jobs} == set(OWNERS)
          and all(job["project"] == DIRECT_PROJECT and job["state"] == "active" and job["step"] == "done"
                  and job["batchId"] == preview["batchId"] and job["canSuspend"] for job in jobs),
          "isolated IAM, project permissions and model activation readback")
    print("两个模拟主账号的同名项目、子用户、项目授权与模型开通均已由后台任务核验")


def bootstrap(origin, ca, mailbox):
    context = ssl.create_default_context(cafile=str(ca)) if ca else True
    settings = dict(base_url=origin, verify=context, trust_env=False, headers={"Origin": origin}, timeout=25)
    owner_password = "T!" + secrets.token_urlsafe(24) + "w9"
    operator_password = "A!" + secrets.token_urlsafe(24) + "j7"
    auth = "/api/internal/auth/"

    def activate(session, name, initial, password):
        login = send(session, auth + "login", {"username": name, "password": initial})
        check(login["user"]["mustChangePassword"], "initial password")
        send(session, auth + "change-password", {"currentPassword": initial, "newPassword": password},
             csrf=login["csrfToken"])
        return send(session, auth + "login", {"username": name, "password": password})["csrfToken"]

    with httpx.Client(**settings) as owner, httpx.Client(**settings) as operator:
        check(send(owner, "/health")["status"] == "ok", "health")
        home = owner.get("/admin")
        check(home.status_code == 200 and "<title>星辰平台 - 瑞池传媒</title>" in home.text and "正在验证会话" in home.text and "noindex" in home.headers["X-Robots-Tag"],
              "built console")
        if not ca:
            lab = owner.get("/lab/")
            check(lab.status_code == 200 and "/lab/assets/" in lab.text, "built local test client")
            check(owner.get("/workspace?test=1").headers["location"] == origin + "/workspace/?test=1",
                  "local canonical redirect")
            for route in ("/workspace/", "/workspace/docs/", "/workspace/models/", "/workspace/studio/"):
                page = owner.get(route)
                canonical = origin + ("/" if route == "/workspace/" else route)
                check(page.status_code == 200 and "<h1>" in page.text and
                      f'<link rel="canonical" href="{canonical}"' in page.text, "local public page " + route)
            check("Disallow: /" in owner.get("/robots.txt").text, "local robots")
            check(owner.get("/health", headers={"Host": "untrusted.invalid"}).status_code == 403, "demo host")
            check(owner.get("/health", headers={"Origin": "https://untrusted.invalid"}).status_code == 403,
                  "demo origin")
        initial = mailbox.pop("本机管理员 owner 的一次性初始密码")
        owner_token = activate(owner, "owner", initial, owner_password)
        setup = send(owner, auth + "totp/setup", {}, csrf=owner_token)
        totp = pyotp.TOTP(setup["secret"])
        send(owner, auth + "totp/confirm", {"code": totp.now()}, csrf=owner_token)
        network = send(owner, "/api/internal/admin/security/login-policy")["network"]
        check(network["allowedIps"] == [HOST] and network["sourceIp"] == HOST, "trusted gateway")
        send(owner, "/api/internal/project/list", status=403)
        credentials = send(owner, "/api/internal/volcengine/credentials")["credentials"]
        check(any(row["projectName"] == "demo_business" and row["pending"] for row in credentials),
              "pending simulated project")
        send(owner, "/api/internal/key-risks", status=403)
        created = send(owner, "/api/internal/admin/users", {
            "username": "operator", "displayName": "本机运营", "currentPassword": owner_password,
        }, status=201, csrf=owner_token)
        operator_token = activate(operator, "operator", created["initialPassword"], operator_password)
        send(operator, "/api/internal/admin/users", status=403)
        send(operator, "/api/internal/admin/audits", status=403)
        send(operator, "/api/internal/volcengine/credentials", status=403)
        cloud = "/api/internal/ark-cloud"
        send(operator, cloud, status=403)
        send(owner, "/api/internal/ark-keys", status=403)
        plan = {"targets": [{"ownerId": account, "project": DIRECT_PROJECT, "template": TEMPLATE,
                             "username": "testStudio"} for account in OWNERS]}
        send(owner, cloud + "/preview", plan, status=403)
        preview = send(owner, cloud + "/preview", plan, csrf=owner_token)
        check(len(preview["plan"]) == 2 and not send(owner, cloud)["jobs"], "isolated multi-owner IAM preview")
        used = verify_onboarding(owner, operator, owner_token, operator_token, owner_password, operator_password, totp)
        sources = send(operator, "/api/internal/project/sources")["sources"]
        check(len(sources) == 2 and {row["accountSuffix"] for row in sources} == {"1001", "2002"},
              "isolated simulated users")
        for row in sources:
            send(operator, "/api/internal/project/create", {"credentialId": row["id"], "revision": row["revision"]},
                 status=201, csrf=operator_token)
        projects = send(operator, "/api/internal/project/list")["projects"]
        check(len({p["name"] for p in projects if p.get("volcProjectName") == "demo_studio"}) == 2,
              "same project name across two simulated accounts")
        verify_cloud_batch(owner, owner_token, owner_password, totp, used, preview)
        send(operator, auth + "logout", {}, csrf=operator_token)
        send(owner, auth + "logout", {}, csrf=owner_token)
    env = {**os.environ, "ADMIN_VERIFY_PASSWORD": operator_password, "NO_PROXY": HOST, "no_proxy": HOST}
    subprocess.run([sys.executable, str(DEPLOY / "verify_admin_auth.py"), "--base-url", origin,
                    "--username", "operator", "--expect-no-store", *(["--ca-file", str(ca)] if ca else [])],
                   check=True, env=env, timeout=60)
    return settings, operator_password


def wait_for_logged(operator, key_id, ready):
    """The last HTTP chunk can reach the client before the ASGI audit commit."""
    deadline = time.monotonic() + 10
    while True:
        logs = send(operator, "/api/internal/call-logs?apiKeyId=" + key_id)
        if ready(logs["items"]):
            return logs
        if time.monotonic() >= deadline:
            raise AssertionError("本机验收未等到对应的请求日志")
        time.sleep(0.1)


def flows(settings, password, mailbox):
    with httpx.Client(**settings) as customer, httpx.Client(**settings) as operator:
        send(customer, "/api/customer/keys", status=401)
        send(customer, "/v1/models", status=401)
        catalog = send(customer, "/api/public/models")
        check(any(row["id"] == MODEL and row["prices"] for row in catalog["data"]), "public pricing")
        phone = "/api/customer/auth/phone/"
        number = {"phone": "13800000000"}
        send(customer, phone + "request", number, status=202)
        session = send(customer, phone + "login", {**number, "code": mailbox.pop("短信验证码")})
        csrf, account = session["csrfToken"], session["account"]
        check(account["phoneMasked"] == "138****0000", "phone masking")
        check(len(customer.cookies) == 2, "customer cookies")
        send(customer, "/api/internal/apikey/list", status=401)
        send(customer, "/api/customer/keys", {"name": "missing-csrf"}, status=403)
        key = send(customer, "/api/customer/keys", {"name": "本机演示"}, status=201, csrf=csrf)
        key_id, original = key["apiKey"]["id"], key["secret"]
        check(any(row["id"] == MODEL for row in send(customer, "/v1/models", bearer=original)["data"]), "project catalog")
        user_path = "/api/customer/keys/" + key_id
        operator_path = "/api/internal/apikey/" + key_id
        login = send(operator, "/api/internal/auth/login", {"username": "operator", "password": password})
        token = login["csrfToken"]
        auth = {"revision": 0, "currentPassword": password}
        send(operator, operator_path + "/rotate", auth, status=409, csrf=token)
        send(operator, operator_path + "/access", {**auth, "allowedIps": ["192.0.2.0/24"], "expiresAt": None},
             method="PUT", csrf=token)
        cases = "/api/internal/key-risks"
        send(customer, cases + "/summary", status=401)
        for _ in range(8):
            send(customer, "/v1/models", bearer=original, status=403)
        wait_for_logged(operator, key_id, lambda rows: sum(r["errorCode"] == "api_key_ip_denied" for r in rows) >= 8)
        send(operator, cases + "/scan", {}, status=403)
        send(operator, cases + "/scan", {}, csrf=token)
        case, = send(operator, cases + "?rule=access_denied")["items"]
        check(case["apiKeyId"] == key_id and case["subject"] == "account:" + account["id"]
              and case["evidence"]["denials"] == 8 and original not in str(case), "denial attribution")
        log, = send(operator, "/api/internal/call-logs?search=" + case["evidence"]["requestId"])["items"]
        check(log["sourceIp"] == HOST and log["errorCode"] == "api_key_ip_denied", "incident drill-down")
        send(operator, operator_path + "/access", {**auth, "revision": 1, "allowedIps": [HOST], "expiresAt": None},
             method="PUT", csrf=token)
        send(customer, user_path + "/access", {"revision": 2, "allowedIps": [HOST], "expiresAt": None},
             method="PUT", csrf=csrf)
        rotated = send(customer, user_path + "/rotate", {"revision": 3}, csrf=csrf)
        send(customer, "/v1/models", bearer=original, status=401)
        wait_for_logged(operator, key_id, lambda rows: any(r["errorCode"] == "invalid_api_key" for r in rows))
        send(operator, cases + "/scan", {}, csrf=token)
        retired, = send(operator, cases + "?rule=access_denied")["items"]
        check(retired["generation"] == case["generation"] and not retired["canSuspend"]
              and retired["evidence"]["errorCode"] == "invalid_api_key"
              and retired["evidence"]["denials"] == 9, "retired key remains traceable only as a rejected credential")
        secret = rotated["secret"]
        check(original != secret and rotated["otherRestrictions"], "rotation preserves operator restrictions")
        decision = {"action": "suspend", "apiKeyId": key_id, "generation": case["generation"], "currentPassword": password}
        endpoint = f"{cases}/{case['id']}/decision"
        send(operator, endpoint, decision, status=409, csrf=token)
        send(operator, endpoint, {**decision, "action": "dismiss"}, csrf=token)
        check(not send(operator, cases)["items"], "alert acknowledgement")
        send(operator, f"/api/internal/billing/toc/accounts/{account['id']}/wallet/grants",
             {"amountYuan": "1.00", "reason": "本机模拟", "sourceId": "demo-credit", "currentPassword": password}, csrf=token)
        response = send(customer, "/v1/chat/completions",
                        {"model": MODEL, "safety_identifier": "local-check", "messages": [{"role": "user", "content": "local"}]}, bearer=secret)
        check(response["choices"][0]["message"]["content"].startswith("本地模拟"), "mocked inference")
        logs = wait_for_logged(operator, key_id, lambda rows: any(r["modelAlias"] == MODEL for r in rows))
        check("本地模拟响应" not in str(logs) and "messages" not in str(logs)
              and secret not in str(logs) and original not in str(logs), "call metadata only")
        wallet = send(customer, "/api/customer/wallet")["wallet"]
        check(int(wallet["reservedMicros"]) == 0 and 0 < int(wallet["availableMicros"]) < 1_000_000, "settlement")
        check(send(customer, "/api/customer/usage")["usage"], "customer usage")
        send(customer, user_path + "/disable", method="PUT", csrf=csrf)
        send(customer, "/v1/models", bearer=secret, status=401)
        events = send(customer, "/api/customer/security/events")["events"]
        actions = {item["action"] for item in events}
        check({"login.phone", "key.created", "key.operator_access", "key.access", "key.rotated", "key.disabled"} <= actions,
              "audit timeline")
        check(secret not in str(events) and original not in str(events), "secret redaction")
        send(customer, "/api/customer/auth/logout", {}, csrf=csrf)
        send(customer, "/api/customer/keys", status=401)
    print("本机验证完成，覆盖真实管理员会话、模拟短信、密钥管理、异常检测与复核、模拟推理、余额结算和安全审计")


def verify_direct_bills(settings, password, mailbox):
    """An independent enterprise sees three amounts, without issuing a relay Key or making an inference."""
    auth = "/api/customer/auth/"
    ledger = "/api/internal/ark-keys"
    direct = "/api/customer/enterprise/ark-bills"
    identity = {"email": "official-bills@example.test", "password": secrets.token_urlsafe(30)}
    with httpx.Client(**settings) as customer, httpx.Client(**settings) as admin:
        csrf = send(admin, "/api/internal/auth/login", {"username": "operator", "password": password})["csrfToken"]
        send(admin, direct, status=401)
        ent = send(admin, "/api/internal/enterprises", {
            "name": "本机模拟直连企业", "email": identity["email"], "enabled": True, "revision": 0,
            "currentPassword": password, "projects": [], "billsOnly": True,
        }, csrf=csrf, status=201)
        day = send(admin, ledger)["latest"]
        key = send(admin, ledger, {
            "ownerId": OWNERS[0], "resourceId": RESOURCE, "cloudProject": DIRECT_PROJECT, "label": "本机模拟分账",
            "enterpriseId": ent["id"], "enterpriseRevision": 1, "currentPassword": password, "start": day,
        }, status=201, csrf=csrf)["id"]
        send(customer, auth + "register", identity, status=202)
        send(customer, auth + "verify-email-code", {**identity, "code": mailbox.pop("邮箱验证码")})
        query = "?month=" + day[:7] + "&keyId=" + key
        send(customer, direct + query, status=404)
        send(customer, ledger, status=401)
        send(admin, ledger + "/sync", {"currentPassword": password, "start": day, "end": day}, csrf=csrf)
        for _ in range(100):
            info = send(admin, ledger + query)["keys"][0]
            if info["status"] == "ready":
                break
            time.sleep(.2)
        else:
            raise AssertionError("loopback split bill was not published")
        change = ledger + "/" + key + "/change"
        send(admin, change, {"operation": "share", "currentPassword": password, "confirmAmounts": True,
                             "revision": 1, "enterpriseRevision": 1}, csrf=csrf)
        overview = send(customer, "/api/customer/enterprise/overview")
        check(overview["arkKeyCount"] == 1 and not overview["projects"], "independent billing only")
        data = send(customer, direct + query)
        check(data["totals"] == {"original": "5.950000", "discounted": "4.400000", "payable": "4.000000"}
              and len(data["keys"][0]["details"]) == 2, "DeepSeek and Seedance billing totals")
        csv = customer.get(direct + query + "&export=true")
        check(csv.status_code == 200 and csv.content.startswith(b"\xef\xbb\xbf") and "DeepSeek" in csv.text
              and "Seedance" in csv.text and RESOURCE not in csv.text and OWNERS[0] not in csv.text, "restricted CSV")
        send(admin, change, {"operation": "hide", "currentPassword": password, "revision": 2}, csrf=csrf)
        send(customer, direct + query + "&export=true", status=404)
    print("已在本机验证跨主账号预览、独立企业、模拟方舟采集、三列金额和查账撤权")


def verify_key_requests(settings, password, mailbox):
    """Issue the first enterprise key through two separate local browser sessions."""
    auth = "/api/customer/auth/"
    suffix = "?application=enterprise"
    requests = "/api/customer/key-requests"
    review = "/api/internal/key-requests"
    identity = {"email": "applications@example.test", "password": secrets.token_urlsafe(30)}
    with httpx.Client(**settings) as client, httpx.Client(**settings) as operator:
        check(send(client, auth + "methods" + suffix)["email"], "application email method")
        send(client, auth + "register" + suffix, identity, status=202)
        session = send(client, auth + "verify-email-code" + suffix, {**identity, "code": mailbox.pop("邮箱验证码")})
        check(session["account"].get("applicationOnly"), "limited initial session")
        csrf = session["csrfToken"]
        send(client, "/api/customer/wallet", status=403)
        send(client, "/api/customer/enterprise/overview", status=403)
        proposal = {
            "kind": "enterprise_first", "company": "本机演示企业", "name": "演示应用",
            "days": 30, "purpose": "本机验证", "allowedIps": [HOST], "nonce": secrets.token_hex(16),
        }
        send(client, requests, proposal, status=403)
        item, = send(client, requests, proposal, csrf=csrf, status=201)["requests"]
        send(client, review, status=401)
        admin = send(operator, "/api/internal/auth/login", {"username": "operator", "password": password})
        url = review + "/" + item["id"]
        scope = send(operator, url + "?projectName=demo_business")["scope"]
        check(any(m["model"] == MODEL for m in scope["models"]), "review project models")
        decision = {
            "action": "approve", "currentPassword": password, "revision": item["revision"], "days": 7,
            "scopeVersion": scope["scopeVersion"], "confirmed": True, "projectName": "demo_business",
        }
        send(operator, url + "/decision", decision, status=403)
        accepted = send(operator, url + "/decision", decision, csrf=admin["csrfToken"])
        check("secret" not in accepted and accepted["request"]["status"] == "approved", "approval without secret")
        mine, = send(client, requests)["requests"]
        claim = requests + "/" + item["id"] + "/claim"
        payload = {"revision": mine["revision"], "currentPassword": identity["password"]}
        issued = send(client, claim, payload, csrf=csrf)
        send(client, claim, payload, csrf=csrf, status=409)
        check(issued["secret"] not in str(send(operator, url)), "operator cannot read the issued credential")
        send(client, "/api/customer/enterprise/overview", status=403)
        send(client, auth + "logout", {}, csrf=csrf)
        session = send(client, auth + "login", identity)
        check(session["account"]["enterprise"]["name"] == proposal["company"], "enterprise membership")
        project = send(client, "/api/customer/enterprise/project?projectName=demo_business")
        check(not project["fullProject"] and [key["id"] for key in project["keys"]] == [issued["keyId"]],
              "only the claimed key is granted")
        send(client, "/v1/models", status=401)
        check(any(m["id"] == MODEL for m in send(client, "/v1/models", bearer=issued["secret"])["data"]),
              "new key works with existing project configuration")
    print("企业首次接入验证通过，覆盖受限邮箱会话、独立审批、一次领取、逐把授权和业务接口隔离")


def verify_restart():
    with tempfile.TemporaryDirectory(prefix="station-restart-test-") as directory:
        sandbox = Path(directory) / "sandbox"
        mailbox = {}
        cookies = None
        for attempt in range(2):
            endpoint = port()
            origin = f"http://{HOST}:{endpoint}"
            with demo_storage(True, directory=sandbox) as db:
                try:
                    with demo_storage(True, directory=sandbox):
                        raise AssertionError("concurrent simulator")
                except RuntimeError as error:
                    check("关闭" in str(error), "single instance lock")
                app = application(db, origin, 0, mailbox.__setitem__, persistent=True)
                with api_server(app, endpoint), httpx.Client(base_url=origin, trust_env=False,
                        headers={"Origin": origin}, cookies=cookies, timeout=30) as client:
                    if not attempt:
                        check(bool(mailbox.pop("本机管理员 owner 的一次性初始密码")), "one-time password")
                        number = {"phone": "13800000000"}
                        send(client, "/api/customer/auth/phone/request", number, status=202)
                        login = send(client, "/api/customer/auth/phone/login",
                                     {**number, "code": mailbox.pop("短信验证码")})
                        key = send(client, "/api/customer/keys", {"name": "演示"}, status=201, csrf=login["csrfToken"])
                        cookies = client.cookies
                    else:
                        check(not mailbox, "restart issued an extra password")
                        session = send(client, "/api/customer/auth/session")
                        check(session["account"]["id"] == login["account"]["id"], "persistent account")
                        send(client, "/api/auth/me", bearer=key["secret"])
                        check(len(send(client, "/api/customer/security/events")["events"]) == 2, "persistent events")
                        send(client, "/api/customer/auth/phone/request", number, status=429)
    print("独立模拟库重启检查完成，单实例锁、账号、密钥、审计与短信频控均有效")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="先安装缺少的前端依赖并构建本机测试版本")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--nginx", default="nginx")
    group.add_argument("--http", action="store_true", help="直接检查本地演示服务，无需 Nginx")
    args = parser.parse_args()
    if args.build:
        build(f"http://{HOST}:3818")
    sys.addaudithook(loopback_only)
    with environment(None if args.http else args.nginx) as (site, cert, inbox, _):
        config, operator_password = bootstrap(site, cert, inbox)
        flows(config, operator_password, inbox)
        verify_key_requests(config, operator_password, inbox)
        verify_direct_bills(config, operator_password, inbox)
    if args.http:
        verify_restart()
