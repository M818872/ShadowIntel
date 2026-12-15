import json
import os
import unittest
from unittest.mock import patch

import requests
from defusedxml import ElementTree

import providers
from intel import policy


class Providers(unittest.TestCase):
    def test_limits_and_validation(self):
        for kind, target in [
            ("ip", "10.0.0.1"),
            ("ip", "::1"),
            ("ip", "169.254.169.254"),
            ("asn", "AS0"),
            ("asn", "4294967296"),
            ("domain", "bad.local"),
            ("domain", "https://example.org"),
            ("company", "a"),
            ("news", "a"),
            ("unknown", "example.org"),
        ]:
            with self.subTest(kind=kind, target=target), self.assertRaises(ValueError):
                providers.jobs(kind, target, {})
        with self.assertRaises(ValueError):
            providers.jobs("email", "example.org", {"selector": "a.b/"})
        self.assertEqual(
            providers.public_ip("2606:4700:4700::1111"), "2606:4700:4700::1111"
        )

    @patch("providers.requests.get")
    def test_bounded_requests_and_no_redirect(self, get):
        response = get.return_value.__enter__.return_value
        response.status_code = 302
        with self.assertRaises(providers.Unavailable):
            providers.fetch("https://example.org")
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        response.status_code = 200
        response.iter_content.return_value = [b"12345"]
        with self.assertRaises(providers.Unavailable):
            providers.fetch("https://example.org", limit=4)

    @patch("providers.fetch")
    def test_dns_policy_assessments(self, fetch):
        def result(label, value):
            fetch.return_value = (
                "https://dns.google",
                {
                    "Status": 0,
                    "Answer": [
                        {
                            "type": 15 if label == "MX" else 16,
                            "data": value,
                            "name": "example.org.",
                        }
                    ],
                },
            )
            row = providers.dns("example.org", label, "known")[0]
            return policy(label, json.loads(row[-1]))

        for label, value, expected in [
            ("MX", "0 .", "Null MX"),
            ("SPF", "v=spf1 -all", "Hard fail"),
            ("SPF", "v=spf1 +all", "Permits all"),
            ("DMARC", "v=DMARC1; p=reject", "Rejection"),
            ("DMARC", "v=DMARC1; p=none", "Monitoring"),
            ("DKIM", "v=DKIM1; p=", "revoked"),
            ("DKIM", "v=DKIM1; p=abc", "advertised"),
            ("MTA-STS", "v=STSv1; id=x", "marker found"),
            ("TLS-RPT", "other", "No matching"),
        ]:
            self.assertIn(expected, result(label, value))
        fetch.return_value = ("dns", {"Status": 2})
        with self.assertRaises(providers.Unavailable):
            providers.dns("example.org", "SPF")

    @patch("providers.fetch")
    def test_dns_partial_outage(self, fetch):
        def lookup(url, params):
            if params["type"] == "MX":
                raise requests.Timeout()
            return url, {"Status": 0}

        fetch.side_effect = lookup
        records, errors, empty = providers.collect("email", "example.org", {})
        self.assertEqual(len(records), 4)
        self.assertEqual(len(errors), 1)
        self.assertIn("MX", errors[0])
        self.assertFalse(empty)

    @patch("providers.fetch")
    def test_registry_projection_and_certificates(self, fetch):
        fetch.side_effect = [
            ("", {"services": [[["com"], ["https://rdap.verisign.com/com/v1/"]]]}),
            (
                "url",
                {
                    "ldhName": "EXAMPLE.COM",
                    "entities": ["private contact"],
                    "events": [],
                },
            ),
        ]
        self.assertNotIn(
            "private contact", providers.registration("example.com")[0][-1]
        )
        fetch.side_effect = None
        fetch.return_value = (
            "url",
            [
                {"name_value": "other.example.com"},
                {
                    "id": 1,
                    "issuer_name": "CA",
                    "name_value": "example.com\nprivate.example.com",
                    "not_before": "2024",
                    "not_after": "2025",
                },
            ],
        )
        records = providers.certificates("example.com")
        self.assertEqual(len(records), 1)
        self.assertNotIn("private.example.com", records[0][-1])

    @patch.dict(os.environ, VT_API_KEY="vt-test", OTX_API_KEY="otx-test")
    @patch("providers.fetch")
    def test_reputation_headers_and_redaction(self, fetch):
        fetch.return_value = (
            "url",
            {
                "data": {
                    "attributes": {
                        "last_analysis_stats": {"harmless": 2, "malicious": 1},
                        "unselected": "secret",
                    }
                }
            },
        )
        row = providers.reputation("example.org", "domain", "VirusTotal")[0]
        self.assertEqual(fetch.call_args.kwargs["headers"], {"x-apikey": "vt-test"})
        self.assertIn("1 malicious verdicts of 3", row[3])
        self.assertNotIn("secret", row[-1])
        fetch.return_value = ("url", {"pulse_info": {"count": 4}})
        row = providers.reputation("8.8.8.8", "ip", "AlienVault OTX")[0]
        self.assertEqual(
            fetch.call_args.kwargs["headers"], {"X-OTX-API-KEY": "otx-test"}
        )
        self.assertEqual(row[3], "4 OTX pulses")
        self.assertNotIn("otx-test", str(row))

    @patch("providers.fetch")
    def test_corporate_and_news(self, fetch):
        fetch.return_value = (
            "gleif",
            {
                "data": [
                    {
                        "id": "id",
                        "attributes": {
                            "entity": {
                                "legalName": {"name": "Example Ltd"},
                                "status": "ACTIVE",
                            }
                        },
                    }
                ]
            },
        )
        self.assertEqual(providers.corporate("example")[0][1], "Example Ltd")
        xml = ElementTree.fromstring(
            "<rss><channel><item><title>AI news</title><link>https://example.org</link></item><item><title>air travel</title><link>https://example.org</link></item></channel></rss>"
        )
        fetch.return_value = ("bbc", xml)
        self.assertEqual(len(providers.news("AI", "business")), 1)

    @patch("providers.fetch")
    def test_network_and_asn(self, fetch):
        fetch.return_value = (
            "ripe",
            {"status": "ok", "data": {"asns": [15169], "prefix": "8.8.8.0/24"}},
        )
        self.assertEqual(providers.network("8.8.8.8", "ip")[0][3], "AS15169")
        fetch.return_value = (
            "ripe",
            {"status": "ok", "data": {"resource": "15169", "holder": "Example"}},
        )
        self.assertEqual(providers.network("AS15169", "asn")[0][3], "Example")

    @patch("providers._feeds", {})
    @patch("providers.fetch")
    def test_drop_feed_is_local_and_cached(self, fetch):
        fetch.return_value = (
            "url",
            [
                {"cidr": "192.0.2.0/24", "sblid": "test"},
                {"type": "metadata", "records": 1},
            ],
        )
        self.assertEqual(providers.drop_check("192.0.2.1")[0][3], "Listed")
        self.assertEqual(providers.drop_check("8.8.8.8")[0][3], "No match")
        fetch.assert_called_once_with(
            "https://www.spamhaus.org/drop/drop_v4.json", lines=True
        )
