"""Aikelai hosted WeChat login. No provider identity or ticket is stored in cleartext."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from urllib.parse import urlencode

import httpx

from .config import Settings
from .errors import ApiError
from .toc_auth import TocAuthService, TocPrincipal, _digest
from .toc_login_settings import CALLBACK_PATH

AUTH_ORIGIN = "https://auth.aikelaidev.cn"
STATE_TTL = 300


def _fingerprint(settings: Settings) -> str:
    key = settings.toc_wechat_hmac_key
    return hmac.new(key.get_secret_value().encode(), ("site:" + settings.toc_wechat_site_key).encode(),
                    hashlib.sha256).hexdigest() if key else ""


def wechat_key_matches(db: sqlite3.Connection, settings: Settings) -> bool:
    row = db.execute("SELECT key_fingerprint FROM toc_wechat_identities LIMIT 1").fetchone()
    return row is None or secrets.compare_digest(row[0], _fingerprint(settings))


def _invalid() -> ApiError:
    return ApiError("微信授权已失效，请在发起登录的浏览器中重新授权", 400, "wechat_authorization_invalid")


def _unavailable() -> ApiError:
    return ApiError("微信登录服务暂不可用，请稍后重试", 503, "wechat_unavailable")


def _conflict() -> ApiError:
    return ApiError("此微信无法绑定，请核对账号后重试", 409, "wechat_binding_conflict")


class WechatLogin:
    def __init__(self, auth: TocAuthService, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.auth = auth
        self.db = auth.database
        self.settings = settings
        self.transport = transport

    def _signed(self, **fields) -> dict:
        params = {"site_key": self.settings.toc_wechat_site_key, "timestamp": int(self.auth.clock()),
                  "nonce": secrets.token_hex(16), **fields}
        canonical = "&".join(f"{k}={params[k]}" for k in sorted(params) if k != "sign" and params[k] not in ("", None))
        key = self.settings.toc_wechat_site_secret.get_secret_value().encode()
        params["sign"] = hmac.new(key, canonical.encode(), hashlib.sha256).hexdigest()
        return params

    def start(self, source_ip: str | None, principal: TocPrincipal | None = None, password: str = "") -> tuple[str, str]:
        self.auth.throttle("wechat-start", source_ip, 60)
        if principal:
            if principal.wechat_bound or not (principal.email or principal.username):
                raise _conflict()
            self.auth.verify_binding_password(principal.account_id, password, method="wechat")
        state = ("b" if principal else "l") + secrets.token_hex(24)
        browser = secrets.token_urlsafe(32)
        now = int(self.auth.clock())
        with self.db.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not wechat_key_matches(db, self.settings):
                raise _unavailable()
            db.execute("DELETE FROM toc_wechat_states WHERE issued_at<=?", (now - STATE_TTL,))
            db.execute("INSERT INTO toc_wechat_states(state_hash,browser_hash,binding_session,issued_at) VALUES(?,?,?,?)",
                       (_digest(state), _digest(browser), principal.session_id if principal else None, now))
        params = self._signed(redirect_uri=self.settings.toc_public_base_url + CALLBACK_PATH,
                              entry_url=self.settings.toc_public_base_url + "/workspace/app/",
                              login_mode="auto", client_state=state)
        return AUTH_ORIGIN + "/oauth/authorize?" + urlencode(params), browser

    def _verify_ticket(self, ticket: str) -> tuple[str, str | None]:
        try:
            with httpx.Client(timeout=8, follow_redirects=False, trust_env=False, transport=self.transport) as client:
                response = client.post(AUTH_ORIGIN + "/api/oauth/ticket/verify", json=self._signed(ticket=ticket))
            if response.status_code != 200:
                raise _unavailable()
            payload = response.json()
            if type(payload.get("code")) is not int or payload["code"] != 0:
                raise _invalid()
            data = payload["data"]
            openid, unionid = data["openid"], data.get("unionid")
            if not isinstance(openid, str) or not openid.strip() or len(openid) > 256:
                raise _invalid()
            if unionid is not None and (not isinstance(unionid, str) or len(unionid) > 256):
                raise _invalid()
            return openid.strip(), (unionid or "").strip() or None
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise _unavailable() from None

    def _identity_digest(self, kind: str, identifier: str) -> str:
        key = self.settings.toc_wechat_hmac_key.get_secret_value().encode()
        raw = f"{self.settings.toc_wechat_site_key}:{kind}:{identifier}"
        return hmac.new(key, raw.encode(), hashlib.sha256).hexdigest()

    def finish(self, ticket: str, state: str, browser: str | None, source_ip: str | None,
               principal: TocPrincipal | None = None) -> dict:
        if (not browser or not re.fullmatch(r"[bl][0-9a-f]{48}", state)
                or not ticket.isascii() or not ticket.isprintable() or not ticket.strip() or "&" in ticket):
            raise _invalid()
        now = int(self.auth.clock())
        binding = principal.session_id if principal else None
        state_hash, ticket_hash = _digest(state), _digest(ticket)
        # Reserve once before contacting the provider. A timeout cannot cause a second exchange.
        with self.db.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            consumed = db.execute(
                "UPDATE OR IGNORE toc_wechat_states SET ticket_hash=? WHERE state_hash=? AND browser_hash=? "
                "AND ticket_hash IS NULL AND binding_session IS ? AND issued_at>?",
                (ticket_hash, state_hash, _digest(browser), binding, now - STATE_TTL),
            )
            if consumed.rowcount != 1:
                raise _invalid()
        openid, unionid = self._verify_ticket(ticket)
        open_hash = self._identity_digest("open", openid)
        union_hash = self._identity_digest("union", unionid) if unionid else None
        now = int(self.auth.clock())
        with self.db.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not wechat_key_matches(db, self.settings) or not db.execute(
                "SELECT 1 FROM toc_wechat_states WHERE state_hash=? AND ticket_hash=? AND issued_at>?",
                (state_hash, ticket_hash, now - STATE_TTL),
            ).fetchone():
                raise _invalid()
            known = db.execute(
                "SELECT w.account_id,w.unionid_digest FROM toc_wechat_identities w "
                "WHERE w.unionid_digest=? OR w.account_id=(SELECT account_id FROM toc_wechat_openids WHERE openid_digest=?)",
                (union_hash, open_hash),
            ).fetchall()
            if len(known) > 1 or (known and union_hash and known[0][1] and known[0][1] != union_hash):
                raise _conflict()
            if principal:
                if known or not db.execute(
                    "SELECT 1 FROM toc_sessions s JOIN toc_account_profiles p ON s.account_id=p.id "
                    "WHERE s.id=? AND s.account_id=? AND s.revoked_at IS NULL AND p.status='active' "
                    "AND p.wechat_verified_at IS NULL AND CAST(s.idle_expires_at AS INTEGER)>? "
                    "AND CAST(s.absolute_expires_at AS INTEGER)>?",
                    (binding, principal.account_id, now, now),
                ).fetchone():
                    raise _conflict()
                account_id = principal.account_id
            elif known:
                account_id = known[0][0]
            else:
                account_id = self.auth.create_account(db, "wechat")
            account = db.execute("SELECT email,status FROM toc_accounts WHERE id=?", (account_id,)).fetchone()
            if not account or account["status"] != "active":
                raise _invalid()
            if not known:
                db.execute("INSERT INTO toc_wechat_identities(account_id,unionid_digest,key_fingerprint) VALUES(?,?,?)",
                           (account_id, union_hash, _fingerprint(self.settings)))
            elif union_hash and not known[0][1]:
                db.execute("UPDATE toc_wechat_identities SET unionid_digest=? WHERE account_id=?", (union_hash, account_id))
            db.execute("INSERT OR IGNORE INTO toc_wechat_openids(openid_digest,account_id) VALUES(?,?)",
                       (open_hash, account_id))
            if principal:
                db.execute("UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP WHERE account_id=? AND id!=? "
                           "AND revoked_at IS NULL", (account_id, binding))
                self.db.record_customer_event(db, account_id, "wechat.bound", source_ip)
                return {"wechatBound": True}
            self.db.record_customer_event(db, account_id, "login.wechat", source_ip)
            return self.auth._create_session_in_connection(db, account_id, account["email"], now)
