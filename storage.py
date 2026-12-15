"""Operator-only database transfer. Never overwrite an existing destination."""

import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def backup(path, stream):
    source = Path(path).resolve()
    if stream.isatty():
        raise ValueError("Redirect backup output to a private file")
    with tempfile.NamedTemporaryFile(dir=source.parent) as tmp:
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db,
            closing(sqlite3.connect(tmp.name)) as dest,
        ):
            db.backup(dest)
        shutil.copyfileobj(tmp, stream)


def restore(path, stream):
    target = Path(path)
    if target.exists():
        raise ValueError("Restore requires an unused database path")
    if stream.isatty():
        raise ValueError("Redirect a trusted SQLite backup to standard input")
    with tempfile.NamedTemporaryFile(dir=target.parent) as tmp:
        shutil.copyfileobj(stream, tmp)
        tmp.flush()
        with closing(sqlite3.connect(tmp.name)) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = {
                r[0]
                for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if (
                version not in (0, 1)
                or not {"cases", "evidence", "findings"} <= tables
                or db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            ):
                raise ValueError("Expected a valid ShadowIntel backup")
            if version == 1:
                with db:
                    db.execute("DELETE FROM sessions")
        os.link(tmp.name, target)
