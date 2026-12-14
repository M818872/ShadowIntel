"""Server-side sessions, authorization, provisioning and local audit."""

import os
import re
import secrets
import time

from flask import Blueprint, abort, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from engine import digest, now

auth = Blueprint("identity", __name__, url_prefix="/api")
COOKIE = "shadowintel_session"
LIFETIME = 8 * 3600
ROLES = ("admin", "analyst", "viewer")
DUMMY = generate_password_hash(secrets.token_hex(32))


def text(data, key, limit=255):
    value = data.get(key)
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or any(
            0xD800 <= ord(c) <= 0xDFFF or ord(c) < 32 and c not in "\r\n\t"
            for c in value
        )
    ):
        raise ValueError(f"Enter a valid {key} (1–{limit} characters)")
    return value.strip()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(
        "[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}", value
    ):
        raise ValueError(
            "Use a name of 1–64 letters, numbers, dots, @, underscores or hyphens"
        )
    return value.lower()


def password_hash(value):
    if (
        not isinstance(value, str)
        or not 14 <= len(value) <= 256
        or len(value.strip()) < 14
    ):
        raise ValueError("Use a password of 14–256 characters")
    return generate_password_hash(value)


def audit_event(db, tenant, actor, action, cid=None, detail=""):
    db.execute(
        "INSERT INTO audit(tenant,actor,action,case_id,detail,created) VALUES(?,?,?,?,?,?)",
        (tenant, actor, action, cid, detail, now()),
    )


def audit(action, cid=None, detail=""):
    audit_event(g.db, g.user["tenant"], g.user["username"], action, cid, detail)


def provision(db, tenant, username, password, reset=False):
    tenant, username = identifier(tenant), identifier(username)
    hashed = password_hash(password)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM tenants WHERE name=?", (tenant,)).fetchone()
        if reset:
            if not row:
                raise ValueError("Unknown tenant")
            uid = db.execute(
                "SELECT id FROM users WHERE tenant=? AND username=? AND role='admin'",
                (row[0], username),
            ).fetchone()
            if not uid:
                raise ValueError("Unknown administrator")
            db.execute(
                "UPDATE users SET password=?,enabled=1 WHERE id=?", (hashed, uid[0])
            )
            db.execute("DELETE FROM sessions WHERE user_id=?", (uid[0],))
            audit_event(db, row[0], "system", "admin.reset", detail=username)
            return
        if (
            row
            and db.execute("SELECT 1 FROM users WHERE tenant=?", (row[0],)).fetchone()
        ):
            raise ValueError("Tenant already initialized")
        tid = (
            row[0]
            if row
            else db.execute("INSERT INTO tenants(name) VALUES(?)", (tenant,)).lastrowid
        )
        db.execute(
            "INSERT INTO users(tenant,username,password,role) VALUES(?,?,?,'admin')",
            (tid, username, hashed),
        )
        audit_event(db, tid, "system", "admin.created", detail=username)


def limit(bucket, maximum, seconds=60):
    ts = int(time.time())
    with g.db:
        g.db.execute("DELETE FROM attempts WHERE expires<=?", (ts,))
        count = g.db.execute(
            """INSERT INTO attempts VALUES(?,1,?)
             ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count""",
            (digest(bucket), ts + seconds),
        ).fetchone()[0]
    if count > maximum:
        abort(429, "Too many requests. Try again later.")


def session_user():
    token = digest(request.cookies.get(COOKIE, ""))
    return g.db.execute(
        """SELECT u.id,u.username,u.tenant,u.role,t.name AS workspace
        FROM sessions s JOIN users u ON s.user_id=u.id JOIN tenants t ON t.id=u.tenant
        WHERE token=? AND expires>? AND enabled=1""",
        (token, int(time.time())),
    ).fetchone()


def guard():
    if request.method not in ("GET", "HEAD"):
        # Cross-site forms cannot attach the custom header. CORS is never enabled.
        if (
            request.headers.get("X-ShadowIntel") != "local"
            or request.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            abort(403)
        if request.endpoint == "upload":
            if request.mimetype != "multipart/form-data":
                abort(415)
        elif (
            not request.is_json
            or request.content_length
            and request.content_length > 100000
        ):
            abort(415)
        elif not isinstance(request.json, dict):
            abort(400)
    if request.endpoint == "identity.login":
        return
    g.user = session_user()
    if not g.user:
        abort(401, "Sign in to continue")
    if (
        request.endpoint in ("identity.members", "identity.events")
        and g.user["role"] != "admin"
    ):
        abort(403)
    if (
        request.method == "POST"
        and g.user["role"] == "viewer"
        and request.endpoint not in ("identity.logout", "identity.change_password")
    ):
        abort(403, "Viewers have read-only access")


@auth.post("/login")
def login():
    limit("login:" + str(request.remote_addr), 15, 300)
    body = request.json
    workspace = identifier(body.get("workspace"))
    username = identifier(body.get("username"))
    password = body.get("password")
    if not isinstance(password, str) or len(password) > 256:
        abort(400)
    row = g.db.execute(
        """SELECT u.* FROM users u JOIN tenants t ON t.id=u.tenant
        WHERE t.name=? AND u.username=?""",
        (workspace, username),
    ).fetchone()
    if (
        not check_password_hash(row["password"] if row else DUMMY, password)
        or not row
        or not row["enabled"]
    ):
        tenant = g.db.execute(
            "SELECT id FROM tenants WHERE name=?", (workspace,)
        ).fetchone()
        with g.db:
            audit_event(g.db, tenant[0] if tenant else None, username, "login.denied")
        abort(401, "Invalid workspace, username or password")
    token = secrets.token_urlsafe(40)
    with g.db:
        g.db.execute(
            "DELETE FROM sessions WHERE expires<=? OR token=?",
            (int(time.time()), digest(request.cookies.get(COOKIE, ""))),
        )
        g.db.execute(
            "INSERT INTO sessions VALUES (?,?,?)",
            (digest(token), row["id"], int(time.time()) + LIFETIME),
        )
        audit_event(g.db, row["tenant"], username, "login")
    response = jsonify(ok=True)
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="Strict",
        secure=os.getenv("COOKIE_SECURE") == "1",
        max_age=LIFETIME,
    )
    return response


@auth.post("/logout")
def logout():
    with g.db:
        g.db.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
        audit("logout")
    response = jsonify(ok=True)
    response.delete_cookie(COOKIE)
    return response


@auth.post("/password")
def change_password():
    limit(f"password:{g.user['id']}", 5, 300)
    password = request.json.get("current")
    old = g.db.execute(
        "SELECT password FROM users WHERE id=?", (g.user["id"],)
    ).fetchone()[0]
    if not isinstance(password, str) or not check_password_hash(old, password):
        raise ValueError("Current password is incorrect")
    hashed = password_hash(request.json.get("password"))
    with g.db:
        cur = g.db.execute(
            "UPDATE users SET password=? WHERE id=? AND password=?",
            (hashed, g.user["id"], old),
        )
        if not cur.rowcount:
            abort(409)
        g.db.execute(
            "DELETE FROM sessions WHERE user_id=? AND token<>?",
            (g.user["id"], digest(request.cookies.get(COOKIE, ""))),
        )
        audit("password.changed")
    return jsonify(ok=True)


@auth.route("/members", methods=["GET", "POST"])
def members():
    tenant = g.user["tenant"]
    if request.method == "POST":
        body = request.json
        name = identifier(body.get("username"))
        role = body.get("role")
        if role not in ROLES or name == g.user["username"]:
            raise ValueError("Choose a valid role and another user")
        with g.db:
            if "enabled" in body:
                if type(body["enabled"]) is not bool:
                    abort(400)
                row = g.db.execute(
                    "UPDATE users SET role=?, enabled=? WHERE username=? AND tenant=? RETURNING id",
                    (role, body["enabled"], name, tenant),
                ).fetchone()
                if not row:
                    abort(404)
                g.db.execute("DELETE FROM sessions WHERE user_id=?", (row[0],))
                audit(
                    "member.updated",
                    detail=f"{name} · {role} · enabled={body['enabled']}",
                )
            else:
                cur = g.db.execute(
                    "INSERT OR IGNORE INTO users(tenant,username,password,role) VALUES (?,?,?,?)",
                    (tenant, name, password_hash(body.get("password")), role),
                )
                if not cur.rowcount:
                    raise ValueError("Username already exists")
                audit("member.created", detail=f"{name} · {role}")
    return jsonify(
        [
            dict(x)
            for x in g.db.execute(
                "SELECT username,role,enabled FROM users WHERE tenant=? ORDER BY username",
                (tenant,),
            )
        ]
    )


@auth.get("/audit")
def events():
    before = request.args.get("before", 2**63 - 1, type=int)
    if not 0 < before < 2**63:
        abort(400)
    return jsonify(
        [
            dict(x)
            for x in g.db.execute(
                "SELECT * FROM audit WHERE tenant=? AND id<? ORDER BY id DESC LIMIT 100",
                (g.user["tenant"], before),
            )
        ]
    )
