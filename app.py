"""Local command line entry point. Production uses corporate:create_app()."""

import argparse
import getpass
import os
import sqlite3
import sys
from contextlib import closing

import storage
from corporate import create_app
from engine import connect
from identity import provision


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["init", "reset-admin", "serve", "backup", "restore"],
        default="serve",
        nargs="?",
    )
    parser.add_argument("--workspace", default="default")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--port", type=int, default=os.getenv("PORT", "3000"))
    args = parser.parse_args()
    os.umask(0o077)
    path = os.getenv("DATABASE_PATH", "shadowintel.db")
    if args.command in ("backup", "restore"):
        try:
            if args.command == "backup":
                storage.backup(path, sys.stdout.buffer)
            else:
                storage.restore(path, sys.stdin.buffer)
        except (ValueError, OSError, sqlite3.Error) as exc:
            parser.error(str(exc))
        return
    if args.command == "serve":
        create_app().run(host="127.0.0.1", port=args.port)
        return
    password = getpass.getpass("Administrator password (14+ characters): ")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        with closing(connect(path)) as db:
            provision(
                db,
                args.workspace,
                args.username,
                password,
                args.command == "reset-admin",
            )
    except ValueError as exc:
        parser.error(str(exc))
    print("Administrator configured.")


if __name__ == "__main__":
    main()
