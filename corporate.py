"""Same-origin Flask API and compiled React client."""

import io
import json
import os
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, g, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

import assistant
import engine
import providers
import reporting
from identity import audit, auth, guard, limit, session_user, text
from intel import file_metadata

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def authorize(cid):
    if not g.db.execute(
        "SELECT 1 FROM cases WHERE id=? AND tenant=?", (cid, g.user["tenant"])
    ).fetchone():
        abort(404, "Investigation not found")


def create_app(database=None):
    app = Flask(
        __name__,
        static_folder=str(ROOT / "frontend/dist/assets"),
        static_url_path="/assets",
    )
    app.config.update(
        MAX_CONTENT_LENGTH=11 * 1024 * 1024,
        MAX_FORM_PARTS=4,
        DATABASE=database or os.getenv("DATABASE_PATH", "shadowintel.db"),
    )
    with closing(engine.connect(app.config["DATABASE"])):
        pass
    app.register_blueprint(auth)

    @app.before_request
    def check_request():
        if request.path.startswith("/api/"):
            g.db = engine.connect(app.config["DATABASE"])
            guard()
            if (
                "user" in g
                and request.headers.get("X-User")
                and request.headers["X-User"] != str(g.user["id"])
            ):
                abort(401, "Session changed. Reload the workspace.")
            if request.view_args and "cid" in request.view_args:
                authorize(request.view_args["cid"])

    @app.teardown_request
    def close(_):
        if "db" in g:
            g.db.close()

    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(ValueError)
    def invalid(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(500)
    def failure(_):
        return jsonify(error="Operation failed. Check the server log."), 500

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    @app.get("/")
    def home():
        return send_file(ROOT / "frontend/dist/index.html")

    @app.get("/mark.svg")
    def mark():
        return send_file(ROOT / "frontend/dist/mark.svg")

    @app.get("/health")
    def health():
        with closing(engine.connect(app.config["DATABASE"])) as db:
            db.execute("SELECT 1 FROM tenants").fetchone()
        return jsonify(status="ok")

    @app.get("/api/me")
    def me():
        return jsonify(
            **dict(g.user),
            providers={
                name: bool(os.getenv(key, "").strip())
                for name, key in providers.KEYS.items()
            },
            gemini_configured=bool(assistant.gemini_key()),
            gemini_model=assistant.GEMINI_MODEL,
            model=os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        )

    @app.route("/api/cases", methods=["GET", "POST"])
    def cases():
        tenant = g.user["tenant"]
        if request.method == "POST":
            data = request.json
            if "domain" in data:
                domain = engine.domain_name(text(data, "domain"))
                title = "Infrastructure assessment · " + domain
                question = f"What can public records establish about {domain}?"
            else:
                title, question = text(data, "title", 180), text(data, "question", 3000)
            with g.db:
                cid = engine.create_case(g.db, title, question, tenant)
                audit("case.created", cid)
            return jsonify(id=cid), 201
        return jsonify(
            [
                dict(r)
                for r in g.db.execute(
                    """SELECT c.*,
          (SELECT count(*) FROM evidence e WHERE e.case_id=c.id) records,
          (SELECT count(*) FROM findings f WHERE f.case_id=c.id) assessments
          FROM cases c WHERE c.tenant=? ORDER BY id DESC""",
                    (tenant,),
                )
            ]
        )

    @app.get("/api/cases/<int:cid>")
    def case(cid):
        with g.db:
            audit("case.viewed", cid)
            snapshot = engine.snapshot(g.db, cid)
            if g.user["role"] != "viewer":
                snapshot["gemini_choices"] = assistant.gemini_choices(snapshot)
            return jsonify(snapshot)

    @app.post("/api/cases/<int:cid>")
    def update(cid):
        data = request.json
        action = text(data, "action")
        if action == "collect":
            limit(f"collect:{g.user['id']}", 12)
            kind = text(data, "kind") if "kind" in data else "domain"
            value = text(data, "target" if "target" in data else "domain")
            records, errors, empty = providers.collect(kind, value, data)
            with g.db:
                g.db.execute("BEGIN IMMEDIATE")
                if not session_user():
                    abort(401)
                saved = sum(
                    engine.add_evidence(g.db, cid, *r, origin="provider") is not None
                    for r in records
                )
                audit("collection." + kind, cid, f"{saved} added, {len(errors)} issues")
            return jsonify(
                saved=saved, duplicates=len(records) - saved, errors=errors, empty=empty
            )
        with g.db:
            if action == "evidence":
                fields = [
                    text(data, k, n)
                    for k, n in (
                        ("source", 2048),
                        ("subject", 512),
                        ("relation", 120),
                        ("object", 1024),
                        ("content", 32000),
                    )
                ]
                eid = engine.add_evidence(g.db, cid, *fields)
                audit(
                    "evidence.created" if eid else "evidence.duplicate",
                    cid,
                    str(eid or ""),
                )
                return jsonify(saved=int(bool(eid)))
            if action == "finding":
                engine.add_finding(
                    g.db,
                    cid,
                    text(data, "claim", 5000),
                    data.get("confidence"),
                    data.get("refs"),
                )
                audit("finding.created", cid)
                return jsonify(saved=1)
            raise ValueError("Unknown action")

    @app.post("/api/cases/<int:cid>/file")
    def upload(cid):
        limit(f"upload:{g.user['id']}", 15)
        file = request.files.get("file")
        if not file or not file.filename:
            raise ValueError("Choose a file")
        name = text(
            {"filename": file.filename.replace("\\", "/").split("/")[-1]}, "filename"
        )
        info = file_metadata(file.read())
        with g.db:
            saved = False
            if request.form.get("save") == "yes":
                eid = engine.add_evidence(
                    g.db,
                    cid,
                    "local:authorized-file",
                    name,
                    "file SHA-256",
                    info["sha256"],
                    json.dumps(info, sort_keys=True),
                    origin="file",
                )
                saved = bool(eid)
                audit("file.saved" if saved else "file.duplicate", cid)
            else:
                audit("file.inspected", cid)
        return jsonify(metadata=info, saved=int(saved))

    @app.get("/api/cases/<int:cid>/integrity")
    def integrity(cid):
        with g.db:
            records = [
                {"id": e["id"], "valid": engine.verified(e)}
                for e in engine.rows(g.db, "evidence", cid)
            ]
            audit(
                "integrity.checked",
                cid,
                f"{sum(not r['valid'] for r in records)} mismatches",
            )
        return jsonify(records=records)

    @app.post("/api/cases/<int:cid>/assistant")
    def analyze(cid):
        limit(f"ai:{g.user['id']}", 5)
        mode = text(request.json, "mode")
        focus = (
            text(request.json, "question", 500) if request.json.get("question") else ""
        )
        provider = request.json.get("provider", "ollama")
        if provider not in ("ollama", "gemini") or mode not in assistant.MODES:
            raise ValueError("Unknown AI provider or task")
        with g.db:
            audit("ai.requested", cid, f"{provider} · {mode}")
        try:
            result = assistant.analyze(
                engine.snapshot(g.db, cid),
                mode,
                focus,
                provider=provider,
                options=request.json,
            )
        except ConnectionError as exc:
            return jsonify(error=str(exc)), 503
        if not session_user():
            abort(401)
        return jsonify(result)

    @app.get("/api/cases/<int:cid>/report")
    def export(cid):
        fmt = request.args.get("format", "pdf")
        if fmt not in reporting.EXPORTS:
            abort(400, "Unsupported format")
        limit(f"export:{g.user['id']}", 20)
        mime, writer = reporting.EXPORTS[fmt]
        with g.db:
            audit("report.exported", cid, fmt)
            data = engine.snapshot(g.db, cid)
        return send_file(
            io.BytesIO(writer(data)),
            mimetype=mime,
            as_attachment=True,
            download_name=f"shadowintel-{cid}.{fmt}",
        )

    return app
