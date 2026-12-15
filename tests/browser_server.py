"""Loopback-only, temporary Playwright fixture. Never opens a configured database."""

import os
import tempfile
from contextlib import closing
from pathlib import Path

from corporate import create_app
from engine import connect
from identity import provision

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "browser.db"
        with closing(connect(path)) as db:
            provision(db, "default", "admin", os.environ["E2E_PASSWORD"])
        os.environ.update(
            OLLAMA_URL="http://127.0.0.1:1",
            GEMINI_API_KEY="",
            COOKIE_SECURE="0",
            VT_API_KEY="",
            OTX_API_KEY="",
        )
        create_app(path).run(host="127.0.0.1", port=5179)
