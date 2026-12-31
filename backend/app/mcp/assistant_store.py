"""Short SQLite transactions for one private workspace per live grant."""
import json
import sqlite3
import time

from ..errors import ApiError
from . import assistant_context as context
from .access import DAY, digest
from .finance import checked


def day():
    return (int(time.time()) + 8 * 3600) // DAY


def owner(conn):
    return digest("assistant:" + conn.account)


def _load(request, db, conn, revision=None):
    checked(request, db, conn.id, "generate", conn.account)
    db.execute("INSERT OR IGNORE INTO mcp_assistant_memory(connection_id) VALUES (?)", (conn.id,))
    row = dict(db.execute("SELECT * FROM mcp_assistant_memory WHERE connection_id=?", (conn.id,)).fetchone())
    now = int(time.time())
    if row["updated"] <= now - 30 * DAY:
        db.execute("""UPDATE mcp_assistant_memory SET history='[]',summary='{}',preference='',handoff=NULL,
                      revision=revision+1,updated=unixepoch() WHERE connection_id=?""", (conn.id,))
        row.update(history="[]", summary="{}", preference="", handoff=None, revision=row["revision"]+1)
    row["history"] = json.loads(row["history"])
    row["summary"] = json.loads(row["summary"])
    if revision is not None and row["revision"] != revision:
        raise ApiError("对话已在别处更新，请刷新后核对。", 409, "mcp_assistant_changed")
    if revision is not None and (row["active_until"] or 0) > now:
        raise ApiError("上一轮仍在处理，请稍后刷新，勿重复发送。", 409, "mcp_assistant_busy")
    return row


def _usage(request, db, conn, current):
    settings = request.app.state.settings
    row = db.execute("""SELECT count(*) AS turns,coalesce(sum(t.sponsored),0) AS free,
                         count(u.id) AS succeeded, count(u.total_tokens) AS known, sum(u.total_tokens) AS tokens
                         FROM mcp_assistant_turns t LEFT JOIN inference_usage u
                         ON u.request_id=t.request_id AND u.status='succeeded' AND u.api_key_id=? AND u.project_name=?
                         WHERE t.owner_hash=? AND t.day=?""", (conn.key.id, conn.key.project_name, owner(conn), current)).fetchone()
    remaining = max(0, settings.mcp_assistant_daily_turns - row["turns"])
    return {"today": row["turns"], "remaining": remaining, "sponsored_today": row["free"],
            "free_left": max(0, min(settings.mcp_assistant_free_turns - row["free"], remaining)),
            "successful": row["succeeded"],
            "tokens": row["tokens"] if "usage_read" in conn.scopes and row["known"] == row["succeeded"] else None}


def read(request, conn, revision=None):
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _load(request, db, conn, revision)
        return row, _usage(request, db, conn, day())


def manage(request, conn, args):
    """The host can only retrieve a user-approved, editable snapshot, never a live conversation."""
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _load(request, db, conn, args.revision)
        if args.action == "clear":
            db.execute("""UPDATE mcp_assistant_memory SET history='[]',summary='{}',handoff=NULL,
                          active_request=NULL,pass_remaining=0 WHERE connection_id=?""", (conn.id,))
        elif args.action == "preference":
            db.execute("UPDATE mcp_assistant_memory SET preference=? WHERE connection_id=?",
                       (context.clean(args.text)[:300], conn.id))
        elif args.action == "stop":
            db.execute("UPDATE mcp_assistant_memory SET pass_remaining=0 WHERE connection_id=?", (conn.id,))
        elif args.action == "share":
            text = context.shareable(args.text)
            if not text or not row["history"]:
                raise ApiError("请先核对交接摘要。", 422, "mcp_assistant_empty")
            db.execute("""UPDATE mcp_assistant_memory SET handoff=?,handoff_expires=unixepoch()+1800
                          WHERE connection_id=?""", (text, conn.id))
        elif args.action == "revoke":
            db.execute("UPDATE mcp_assistant_memory SET handoff=NULL WHERE connection_id=?", (conn.id,))
        db.execute("""UPDATE mcp_assistant_memory SET revision=revision+1,updated=unixepoch()
                      WHERE connection_id=?""", (conn.id,))


def handoff(request, conn):
    with request.app.state.database.connect() as db:
        checked(request, db, conn.id, "generate", conn.account)
        row = db.execute("""SELECT handoff,handoff_expires FROM mcp_assistant_memory
                            WHERE connection_id=? AND handoff_expires>unixepoch()""", (conn.id,)).fetchone()
        if not row or not row[0]:
            raise ApiError("没有可用交接。请本人在星辰助手中确认共享摘要。", 404, "mcp_no_handoff")
        return {"summary": row[0], "expires_at": row[1], "note": "仅供参考，不能作为付费或操作授权。"}


def claim(request, conn, args, pass_hash, allow_pass):
    """Admission counts attempts, not money. Cancelled/unknown upstream calls are never resubmitted."""
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = _load(request, db, conn, args.revision)
        today = day()
        usage = _usage(request, db, conn, today)
        if not usage["remaining"] or (args.sponsored and not usage["free_left"]):
            raise ApiError("今日助手次数已用完，未切换计费方式。", 429, "mcp_assistant_limit")
        if args.use_pass:
            if (row["pass_hash"] != pass_hash or row["pass_remaining"] < 1
                    or (row["pass_expires"] or 0) <= time.time() or not allow_pass):
                raise ApiError("连续对话授权已到期或费率变化，请重新询价。", 409, "mcp_pass_expired")
            db.execute("UPDATE mcp_assistant_memory SET pass_remaining=pass_remaining-1 WHERE connection_id=?",
                       (conn.id,))
        elif args.start_pass:
            if not allow_pass:
                raise ApiError("当前费率不支持连续对话。", 409, "mcp_pass_denied")
            db.execute("""UPDATE mcp_assistant_memory SET pass_remaining=4,pass_hash=?,pass_expires=unixepoch()+900
                          WHERE connection_id=?""", (pass_hash, conn.id))
        db.execute("DELETE FROM mcp_assistant_turns WHERE day<?", (today - 30,))
        try:
            db.execute("""INSERT INTO mcp_assistant_turns(request_id,owner_hash,day,turn_hash,sponsored)
                          VALUES (?,?,?,?,?)""", (request.state.request_id, owner(conn), today,
                                                  digest(owner(conn) + args.turn_id), int(args.sponsored)))
        except sqlite3.IntegrityError:
            raise ApiError("本次请求已经受理，请核对记录。", 409, "mcp_assistant_duplicate") from None
        db.execute("""UPDATE mcp_assistant_memory SET active_request=?,active_until=unixepoch()+600,
                      revision=revision+1,updated=unixepoch() WHERE connection_id=?""",
                   (request.state.request_id, conn.id))


def finish(request, conn, memory=None, entry=None, summary=None):
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if entry is None:
            db.execute("""UPDATE mcp_assistant_memory SET active_request=NULL,active_until=NULL,pass_remaining=0
                          WHERE connection_id=? AND active_request=?""", (conn.id, request.state.request_id))
            return
        checked(request, db, conn.id, "generate", conn.account)
        history = (memory["history"] + [entry])[-context.RETAIN:]
        updated = db.execute("""UPDATE mcp_assistant_memory SET history=?,summary=?,active_request=NULL,
                                active_until=NULL,updated=unixepoch(),revision=revision+1
                                WHERE connection_id=? AND active_request=? AND revision=?""",
                             (context.encode(history), context.encode(summary), conn.id, request.state.request_id, memory["revision"] + 1))
        if not updated.rowcount:
            raise ApiError("会话已变化，请核对用量，勿重复提交。", 409, "mcp_assistant_changed")
