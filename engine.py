"""Local storage. Callers authorize the case before accessing any child rows."""

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def now():
    return datetime.now(UTC).isoformat()


def domain_name(value):
    value = value.strip().lower().rstrip(".")
    if (
        len(value) > 253
        or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value
        )
        or value.endswith((".localhost", ".local", ".internal", ".onion", ".home.arpa"))
    ):
        raise ValueError("Enter a public domain, e.g. example.org")
    return value


def digest(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def fingerprint(row):
    fields = (
        "id",
        "case_id",
        "source",
        "subject",
        "relation",
        "object",
        "sha256",
        "collected",
        "origin",
    )
    return digest(json.dumps([row[k] for k in fields], separators=(",", ":")))


def verified(row):
    return (
        digest(row["content"]) == row["sha256"]
        and fingerprint(row) == row["fingerprint"]
    )


def connect(path="shadowintel.db"):
    if str(path) != ":memory:" and not Path(path).exists():
        Path(path).touch(mode=0o600)
    db = sqlite3.connect(path, timeout=12)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        # Initial upgrade only. Serialize bootstrap even with concurrent workers.
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                if (
                    db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cases'"
                    ).fetchone()
                    and str(path) != ":memory:"
                ):
                    backup = Path(str(path) + ".pre-v1.bak")
                    backup.touch(mode=0o600, exist_ok=False)
                    source = sqlite3.connect(path)
                    dest = sqlite3.connect(backup)
                    try:
                        source.backup(dest)
                    finally:
                        dest.close()
                        source.close()
                schema = Path(__file__).with_name("schema.sql").read_text()
                for statement in schema.split(";"):
                    if statement.strip():
                        db.execute(statement)
                for row in db.execute("SELECT * FROM evidence"):
                    db.execute(
                        "UPDATE evidence SET fingerprint=? WHERE id=?",
                        (fingerprint(row), row["id"]),
                    )
                db.execute("PRAGMA user_version=1")
    elif version != 1:
        db.close()
        raise RuntimeError("Unsupported database version. Check the upgrade guide.")
    return db


def create_case(db, title, question, tenant=1):
    if not title.strip() or not question.strip():
        raise ValueError("Title and question are required")
    return db.execute(
        "INSERT INTO cases(title,question,tenant,created) VALUES (?,?,?,?)",
        (title, question, tenant, now()),
    ).lastrowid


def add_evidence(db, case_id, source, subject, relation, obj, content, origin="manual"):
    checksum = digest(content)
    # Conditional insert under SQLite's writer lock also handles concurrent retries.
    values = (case_id, source, subject, relation, obj)
    cur = db.execute(
        """INSERT INTO evidence(case_id,source,subject,relation,object,content,collected,sha256,origin)
        SELECT ?,?,?,?,?,?,?,?,? WHERE NOT EXISTS (
        SELECT 1 FROM evidence WHERE case_id=? AND source=? AND subject=? AND relation=? AND object=? AND sha256=? AND origin=?)""",
        (*values, content, now(), checksum, origin, *values, checksum, origin),
    )
    if not cur.rowcount:
        return None
    row = db.execute("SELECT * FROM evidence WHERE id=?", (cur.lastrowid,)).fetchone()
    db.execute(
        "UPDATE evidence SET fingerprint=? WHERE id=?",
        (fingerprint(row), cur.lastrowid),
    )
    return cur.lastrowid


def rows(db, table, case_id):
    if table not in ("evidence", "findings"):
        raise ValueError("Invalid table")
    return [
        dict(r)
        for r in db.execute(
            f"SELECT * FROM {table} WHERE case_id=? ORDER BY id", (case_id,)
        )
    ]


def add_finding(db, case_id, claim, confidence, refs):
    valid = {r["id"] for r in rows(db, "evidence", case_id) if verified(r)}
    if (
        not claim.strip()
        or confidence not in ("Low", "Medium", "High")
        or not isinstance(refs, list)
        or not refs
        or any(type(r) is not int or r not in valid for r in refs)
    ):
        raise ValueError(
            "A finding needs confidence and valid, intact evidence from this case"
        )
    db.execute(
        "INSERT INTO findings(case_id,claim,confidence,refs,created) VALUES (?,?,?,?,?)",
        (case_id, claim, confidence, json.dumps(sorted(set(refs))), now()),
    )


def report(db, cid):
    from reporting import markdown

    return markdown(snapshot(db, cid))


def snapshot(db, cid):
    from intel import correlate, overview

    case = dict(db.execute("SELECT * FROM cases WHERE id=?", (cid,)).fetchone())
    evidence = rows(db, "evidence", cid)
    for e in evidence:
        e["valid"] = verified(e)
    intact = {e["id"] for e in evidence if e["valid"]}
    findings = rows(db, "findings", cid)
    for f in findings:
        f["refs"] = json.loads(f["refs"])
        f["valid"] = bool(f["refs"]) and set(f["refs"]) <= intact
    return dict(
        case=case,
        evidence=evidence,
        findings=findings,
        stats=overview(evidence),
        insights=correlate(evidence),
    )


# Offline training fixture only. Never inserted by the web application.
def demo(db):
    cid = create_case(
        db,
        "Demo: infrastructure verification",
        "What can public records establish about demo.example?",
    )
    a = add_evidence(
        db,
        cid,
        "synthetic://dns",
        "demo.example",
        "A",
        "192.0.2.10",
        '{"A":"192.0.2.10"}',
    )
    b = add_evidence(
        db,
        cid,
        "synthetic://archive",
        "demo.example",
        "historical A",
        "192.0.2.10",
        '{"historical_A":"192.0.2.10"}',
    )
    add_finding(
        db,
        cid,
        "Two simulated records associate the domain with the same documentation IP. Ownership and intent are unknown.",
        "Medium",
        [a, b],
    )
    return cid
