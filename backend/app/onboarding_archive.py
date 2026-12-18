"""Store original TXT bytes separately from the credentials used by the gateway."""

from __future__ import annotations

import json
import sqlite3
from typing import TYPE_CHECKING

from .errors import ApiError

if TYPE_CHECKING:
    from .provider_relay import CredentialVault


# A colon is not permitted in a user-supplied credentialRef or a deployment reference.
TXT_PREFIX = "txt:"


def archive_txt(
    connection: sqlite3.Connection, vault: CredentialVault, order_id: str, project: str,
    source: bytes, credentials: dict[str, str],
) -> None:
    context = f"{TXT_PREFIX}{order_id}:{project}:"
    iam = None
    if "credential_id" not in credentials:
        identity = {k: credentials[k] for k in ("access_key_id", "secret_access_key")}
        iam = vault.seal_record(context + "iam", json.dumps(identity).encode())
    connection.execute(
        "INSERT INTO customer_onboarding_txt(order_id,source_ciphertext,iam_ciphertext,ark_ciphertext) "
        "VALUES (?,?,?,?)",
        (order_id, vault.seal_record(context + "source", source),
         iam,
         vault.seal_record(context + "ark", credentials["ark_api_key"].encode())),
    )


def txt_account(
    connection: sqlite3.Connection, vault: CredentialVault, ref: str, project: str,
    *, require_ark: bool = False, credential_id: str | None = None,
) -> dict[str, str]:
    # Normal operations never read the original, which may include unrelated login information.
    row = connection.execute(
        "SELECT iam_ciphertext,ark_ciphertext FROM customer_onboarding_txt WHERE order_id=?",
        (ref.removeprefix(TXT_PREFIX),),
    ).fetchone()
    if not row or (not credential_id and not row[0]) or (require_ark and not row[1]):
        raise ApiError("未找到此项目的专用开通凭证", 503, "onboarding_account_unavailable")
    context = f"{ref}:{project}:"
    if credential_id:
        account = {"credential_id": credential_id}
    else:
        account = json.loads(vault.open_record(context + "iam", row[0]))
    if require_ark:
        account["ark_api_key"] = vault.open_record(context + "ark", row[1]).decode()
    return account
