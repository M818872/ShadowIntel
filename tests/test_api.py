import csv
import io
import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import requests
from PIL import Image
from pypdf import PdfReader

import engine
import storage
from corporate import create_app
from identity import provision

PASSWORD = "only a test password!"
HEADERS = {"X-ShadowIntel": "local"}
MANUAL = {
    "action": "evidence",
    "source": "https://example.org",
    "subject": "example.org",
    "relation": "publishes",
    "object": "=SUM(1,2)",
    "content": "a,b\n<unknown> & text",
}


class Storage(unittest.TestCase):
    def test_upgrade_does_not_rewrite_content_or_invent_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                CREATE TABLE cases(id INTEGER PRIMARY KEY,title TEXT,question TEXT);
                CREATE TABLE evidence(id INTEGER PRIMARY KEY,case_id INTEGER,source TEXT,subject TEXT,relation TEXT,object TEXT,content TEXT,collected TEXT,sha256 TEXT);
                CREATE TABLE findings(id INTEGER PRIMARY KEY,case_id INTEGER,claim TEXT,confidence TEXT,refs TEXT);
                INSERT INTO cases VALUES(9,'existing','why?');
                INSERT INTO findings VALUES(4,9,'known','High','[12]');
                """)
                db.execute(
                    "INSERT INTO evidence VALUES(12,9,'citation','a','b','c','original','2024-01-01',?)",
                    (engine.digest("original"),),
                )
                db.commit()
            for _ in range(2):
                with closing(engine.connect(path)) as db:
                    data = engine.snapshot(db, 9)
                    self.assertTrue(data["evidence"][0]["valid"])
                    self.assertTrue(data["findings"][0]["valid"])
                    self.assertIsNone(data["case"]["created"])
                    self.assertEqual(data["case"]["tenant"], 1)
                    self.assertEqual(data["evidence"][0]["collected"], "2024-01-01")
            with closing(sqlite3.connect(str(path) + ".pre-v1.bak")) as backup:
                self.assertEqual(
                    backup.execute("SELECT * FROM cases").fetchone(),
                    (9, "existing", "why?"),
                )
                self.assertEqual(
                    backup.execute("SELECT content FROM evidence").fetchone(),
                    ("original",),
                )

    def test_parallel_insert(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "concurrent.db"
            with closing(engine.connect(path)) as db, db:
                cid = engine.create_case(db, "case", "why")

            def insert(_):
                with closing(engine.connect(path)) as conn, conn:
                    return engine.add_evidence(conn, cid, "s", "a", "b", "c", "d")

            with ThreadPoolExecutor(4) as threads:
                self.assertEqual(
                    sum(bool(i) for i in threads.map(insert, range(12))), 1
                )


class API(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        self.app = create_app(self.path)
        self.app.testing = True
        self.client = self.app.test_client()
        self.db = engine.connect(self.path)
        self.addCleanup(self.db.close)
        provision(self.db, "default", "admin", PASSWORD)
        self.login()
        self.create_case()

    def post(self, path, data):
        return self.client.post("/api/" + path, json=data, headers=HEADERS)

    def get(self, path):
        return self.client.get("/api/" + path)

    def login(self, workspace="default", username="admin", password=PASSWORD):
        res = self.post(
            "login", dict(workspace=workspace, username=username, password=password)
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn("HttpOnly", res.headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", res.headers["Set-Cookie"])

    def create_case(self):
        result = self.post("cases", dict(title="Case", question="Question?", tenant=99))
        self.assertEqual(result.status_code, 201)
        self.case = "cases/" + str(result.json["id"])

    def test_security_controls(self):
        self.assertEqual(self.client.post("/api/cases", json=MANUAL).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/cases",
                json=MANUAL,
                headers={**HEADERS, "Sec-Fetch-Site": "cross-site"},
            ).status_code,
            403,
        )
        self.assertEqual(self.post("cases", []).status_code, 400)
        self.assertEqual(
            self.post("cases", {"domain": "http://localhost"}).status_code, 400
        )
        self.assertEqual(
            self.post(self.case, {"action": "evidence", "subject": 5}).status_code, 400
        )
        self.assertEqual(self.post(self.case, {"action": "unknown"}).status_code, 400)
        self.assertEqual(self.get(self.case + "/report?format=html").status_code, 400)
        self.assertEqual(self.get("me").headers["Cache-Control"], "no-store")
        self.assertIn(
            "frame-ancestors 'none'", self.get("me").headers["Content-Security-Policy"]
        )
        self.assertEqual(self.post("logout", {}).status_code, 200)
        for path in (
            "me",
            "cases",
            self.case,
            self.case + "/integrity",
            self.case + "/report",
            "members",
            "audit",
        ):
            self.assertEqual(self.get(path).status_code, 401)
        self.assertEqual(
            self.post(
                "login", dict(workspace="default", username="admin", password="wrong")
            ).status_code,
            401,
        )
        self.db.execute("UPDATE attempts SET count=15")
        self.db.commit()
        self.assertEqual(
            self.post(
                "login", dict(workspace="default", username="admin", password=PASSWORD)
            ).status_code,
            429,
        )

    def test_tenant_boundaries(self):
        self.post(self.case, MANUAL)
        provision(self.db, "other", "admin", PASSWORD)
        self.login("other")
        self.assertEqual(self.get("cases").json, [])
        for suffix in ("", "/report", "/report?format=json", "/integrity"):
            self.assertEqual(self.get(self.case + suffix).status_code, 404)
        for suffix in ("", "/assistant"):
            self.assertEqual(self.post(self.case + suffix, MANUAL).status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/" + self.case + "/file",
                headers=HEADERS,
                content_type="multipart/form-data",
            ).status_code,
            404,
        )
        self.create_case()
        self.assertEqual(
            self.post(
                self.case,
                dict(action="finding", refs=[1], claim="foreign", confidence="High"),
            ).status_code,
            400,
        )
        self.assertTrue(all(e["tenant"] == 2 for e in self.get("audit").json))

    def test_role_edits_revocation_and_audit(self):
        admin = self.client
        self.assertEqual(
            self.post(
                "members", dict(username="pat", password=PASSWORD, role="analyst")
            ).status_code,
            200,
        )
        self.client = self.app.test_client()
        self.login(username="pat")
        self.assertEqual(self.post(self.case, MANUAL).status_code, 200)
        self.assertEqual(self.get("audit").status_code, 403)
        self.assertEqual(self.get("members").status_code, 403)
        for enabled in (True, False):
            r = admin.post(
                "/api/members",
                json=dict(username="pat", role="viewer", enabled=enabled),
                headers=HEADERS,
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(self.get("me").status_code, 401)
            if enabled:
                self.login(username="pat")
                self.assertEqual(self.get(self.case + "/report").status_code, 200)
                self.assertEqual(
                    self.post("cases", dict(title="test", question="x")).status_code,
                    403,
                )
                self.assertEqual(self.post(self.case, MANUAL).status_code, 403)
                self.assertEqual(
                    self.post(self.case + "/assistant", {}).status_code, 403
                )
        audit = admin.get("/api/audit").json
        self.assertIn("member.updated", [r["action"] for r in audit])
        self.assertNotIn(PASSWORD, str(audit))
        self.assertNotIn(MANUAL["content"], str(audit))
        self.assertEqual(
            self.post(
                "login", dict(username="pat", workspace="default", password=PASSWORD)
            ).status_code,
            401,
        )

    def test_password_rotation_and_expiration(self):
        old = self.client
        self.client = self.app.test_client()
        self.login()
        self.assertEqual(
            self.post(
                "password", {"current": "incorrect", "password": PASSWORD}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.post(
                "password", {"current": PASSWORD, "password": PASSWORD + "."}
            ).status_code,
            200,
        )
        self.assertEqual(old.get("/api/me").status_code, 401)
        self.login(password=PASSWORD + ".")
        with self.db:
            self.db.execute("UPDATE sessions SET expires=0")
        self.assertEqual(self.get("me").status_code, 401)
        provision(self.db, "default", "admin", PASSWORD, reset=True)
        self.login()

    def test_correlation_dedup_and_tamper(self):
        for n in (1, 0):
            self.assertEqual(self.post(self.case, MANUAL).json["saved"], n)
        self.post(self.case, {**MANUAL, "source": "other"})
        self.assertEqual(self.get(self.case).json["insights"][0]["refs"], [2, 1])
        finding = dict(
            action="finding", claim="Repeated", confidence="Medium", refs=[1, 2]
        )
        self.assertEqual(self.post(self.case, finding).status_code, 200)
        with self.db:
            self.db.execute("UPDATE evidence SET source='modified' WHERE id=1")
            self.db.execute("UPDATE evidence SET content='modified' WHERE id=2")
        self.assertEqual(
            self.get(self.case + "/integrity").json["records"],
            [{"id": i, "valid": False} for i in [1, 2]],
        )
        self.assertEqual(self.get(self.case).json["insights"], [])
        self.assertFalse(self.get(self.case).json["findings"][0]["valid"])
        self.assertEqual(self.post(self.case, finding).status_code, 400)
        self.assertEqual(
            self.post(self.case + "/assistant", {"mode": "brief"}).status_code, 400
        )

    def test_local_file_and_images(self):
        def upload(raw, save="yes"):
            response = self.client.post(
                "/api/" + self.case + "/file",
                headers=HEADERS,
                data={"file": (io.BytesIO(raw), "test.png"), "save": save},
            )
            response.request.input_stream.close()
            return response

        raw = io.BytesIO()
        Image.new("RGB", (32, 20)).save(raw, "PNG")
        self.assertEqual(upload(raw.getvalue(), "no").json["metadata"]["width"], 32)
        self.assertEqual(self.get(self.case).json["evidence"], [])
        self.assertEqual(upload(raw.getvalue()).json["saved"], 1)
        self.assertEqual(upload(raw.getvalue()).json["saved"], 0)
        self.assertEqual(
            upload(b"confidential contents").json["metadata"]["format"], "UTF-8 text"
        )
        self.assertNotIn("confidential contents", self.get(self.case).text)
        self.assertEqual(upload(b"\x89PNG").status_code, 400)
        self.assertEqual(upload(bytes(10 * 1024 * 1024 + 1)).status_code, 400)

    def test_backup_restore(self):
        self.post(self.case, MANUAL)
        output = io.BytesIO()
        storage.backup(self.path, output)
        output.seek(0)
        with self.assertRaises(ValueError):
            storage.restore(self.path, output)
        path = self.path.with_name("recovered.db")
        storage.restore(path, output)
        with closing(engine.connect(path)) as db:
            self.assertTrue(engine.verified(engine.rows(db, "evidence", 1)[0]))
            self.assertEqual(
                db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0
            )

    def test_exports_and_restart(self):
        self.post(self.case, MANUAL)
        self.post(
            self.case,
            dict(action="finding", claim="Reviewed text", refs=[1], confidence="Low"),
        )
        self.client = create_app(self.path).test_client()
        self.login()

        def export(fmt):
            r = self.get(self.case + "/report?format=" + fmt)
            self.assertEqual(r.status_code, 200)
            self.assertIn("attachment", r.headers["Content-Disposition"])
            return r.data

        self.assertIn(
            "Reviewed text",
            PdfReader(io.BytesIO(export("pdf"))).pages[0].extract_text(),
        )
        csvrows = list(csv.DictReader(io.StringIO(export("csv").decode("utf-8-sig"))))
        self.assertEqual(csvrows[-1]["object"], "'=SUM(1,2)")
        self.assertEqual(csvrows[-1]["content"], MANUAL["content"])
        self.assertEqual(json.loads(export("json"))["findings"][0]["refs"], [1])
        self.assertIn(b"Reviewed text", export("md"))

    def gemini_request(self):
        self.post(self.case, MANUAL)
        return {
            "mode": "summary",
            "provider": "gemini",
            "consent": True,
            "question": "Explain the published value",
            "selection": self.get(self.case).json["gemini_choices"],
        }

    @patch.dict(os.environ, GEMINI_API_KEY="")
    @patch("assistant.requests.post")
    def test_gemini_selection_consent_and_key_required(self, post):
        data = self.gemini_request()
        endpoint = self.case + "/assistant"
        self.assertEqual(self.post(endpoint, data).status_code, 400)
        data["api_key"] = "test-key-for-this-request"
        for change in [
            {"consent": "true"},
            {"selection": []},
            {"selection": [{**data["selection"][0], "observation": "changed"}]},
            {"selection": data["selection"] * 2},
        ]:
            self.assertEqual(self.post(endpoint, {**data, **change}).status_code, 400)
        post.assert_not_called()

    @patch.dict(os.environ, GEMINI_API_KEY="")
    @patch("assistant.requests.post")
    def test_gemini_shares_only_selected_public_fields(self, post):
        data = self.gemini_request()
        data["api_key"] = "test-key-for-this-request"
        self.post(self.case, {**MANUAL, "object": "unselected"})
        self.client.post(
            "/api/" + self.case + "/file",
            headers=HEADERS,
            data={"file": (io.BytesIO(b"test"), "private.txt"), "save": "yes"},
        )
        self.assertEqual(len(self.get(self.case).json["gemini_choices"]), 2)
        response = post.return_value
        response.status_code = 200
        result = {
            "refs": [1],
            "interpretation": "Review",
            "limitations": "Partial",
            "next_step": "Compare",
        }
        response.json.return_value = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"thought": True, "text": "excluded"},
                            {"text": json.dumps(result)},
                        ]
                    },
                }
            ]
        }
        res = self.post(self.case + "/assistant", data)
        self.assertEqual(res.status_code, 200, res.json)
        self.assertTrue(res.json["review_required"])
        self.assertEqual(res.json["considered"], [1])
        self.assertEqual(res.json["provider"], "gemini")
        args = post.call_args
        self.assertEqual(
            args.args,
            (
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
            ),
        )
        self.assertFalse(args.kwargs["allow_redirects"])
        self.assertEqual(args.kwargs["headers"], {"x-goog-api-key": data["api_key"]})
        body = args.kwargs["json"]
        sent = json.loads(body["contents"][0]["parts"][0]["text"].split("\n")[0])
        self.assertEqual(
            sent, {"analyst_focus": data["question"], "evidence": data["selection"]}
        )
        self.assertEqual(
            set(sent["evidence"][0]), {"subject", "relation", "id", "observation"}
        )
        for phrase in (
            "unselected",
            "private.txt",
            MANUAL["source"],
            "Question?",
            data["api_key"],
        ):
            self.assertNotIn(phrase, str(body))
        self.assertNotIn(
            data["api_key"], res.text + self.get("audit").text + self.get("me").text
        )
        self.assertNotIn("excluded", res.text)
        self.assertFalse(self.get(self.case).json["findings"])
        result["refs"] = [2]
        response.json.return_value["candidates"][0]["content"]["parts"] = [
            {"text": json.dumps(result)}
        ]
        self.assertEqual(self.post(self.case + "/assistant", data).status_code, 503)

    @patch.dict(os.environ, GEMINI_API_KEY="test-operator-server-key")
    @patch("assistant.requests.post")
    def test_gemini_ignores_other_cases_and_damaged_evidence(self, post):
        data = self.gemini_request()
        original = self.case
        self.create_case()
        self.assertEqual(self.post(self.case + "/assistant", data).status_code, 400)
        with self.db:
            self.db.execute("UPDATE evidence SET content='changed' WHERE id=1")
        self.assertEqual(self.get(original).json["gemini_choices"], [])
        self.assertEqual(self.post(original + "/assistant", data).status_code, 400)
        post.assert_not_called()

    @patch.dict(os.environ, GEMINI_API_KEY="test-operator-server-key")
    @patch("assistant.requests.Session.post")
    @patch("assistant.requests.post")
    def test_gemini_provider_failures_and_no_fallback(self, post, local):
        data = self.gemini_request()
        self.assertTrue(self.get("me").json["gemini_configured"])
        self.assertNotIn("test-operator-server-key", self.get("me").text)
        for code, issue in [
            (403, "denied"),
            (429, "quota"),
            (302, "unavailable"),
            (200, "declined"),
        ]:
            post.return_value.status_code = code
            post.return_value.json.return_value = {
                "promptFeedback": {"blockReason": "SAFETY"},
                "error": "private detail",
            }
            res = self.post(self.case + "/assistant", data)
            self.assertEqual(res.status_code, 503)
            self.assertIn(issue, res.json["error"])
            self.assertNotIn("private detail", res.text)
        post.side_effect = requests.Timeout("private detail")
        res = self.post(self.case + "/assistant", data)
        self.assertEqual(res.status_code, 503)
        self.assertNotIn("private detail", res.text)
        self.assertEqual(post.call_count, 5)
        local.assert_not_called()

    @patch("assistant.requests.Session.post")
    def test_agent_uses_only_valid_citations(self, post):
        self.post(self.case, MANUAL)
        endpoint = self.case + "/assistant"
        result = {
            "refs": [1],
            "interpretation": "Review",
            "limitations": "Partial",
            "next_step": "Compare",
        }
        for refs, expected in [([1], 200), ([2], 503), ([], 503), ([True], 503)]:
            post.return_value.json.return_value = {
                "response": json.dumps({**result, "refs": refs})
            }
            res = self.post(endpoint, {"mode": "gaps"})
            self.assertEqual(res.status_code, expected)
            if expected == 200:
                self.assertTrue(res.json["review_required"])
                self.assertIn("example.org", res.json["observations"][0]["text"])
        post.side_effect = requests.Timeout()
        self.assertEqual(self.post(endpoint, {"mode": "brief"}).status_code, 503)
        self.assertEqual(self.get(self.case).json["findings"], [])

    @patch("providers.fetch")
    def test_passive_lookup_and_missing_keys(self, fetch):
        fetch.return_value = (
            "https://stat.ripe.net",
            {"status": "ok", "data": {"asns": [15169], "prefix": "8.8.8.0/24"}},
        )
        with patch.dict(os.environ, VT_API_KEY="", OTX_API_KEY=""):
            data = {
                "action": "collect",
                "kind": "ip",
                "target": "8.8.8.8",
                "reputation": True,
            }
            self.assertEqual(self.post(self.case, data).json["saved"], 1)
            result = self.post(self.case, data).json
            self.assertEqual(result["duplicates"], 1)
            self.assertEqual(len(result["errors"]), 2)
            self.assertEqual(fetch.call_count, 2)
