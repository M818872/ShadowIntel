"""Bounded passive lookups. No URL, redirect, or model-chosen destination is accepted from a client."""

import ipaddress
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import urlsplit

import requests
from defusedxml import ElementTree

from engine import domain_name

DNS = {"A": 1, "AAAA": 28, "MX": 15, "NS": 2, "TXT": 16, "CAA": 257, "DS": 43}
EMAIL = {
    "SPF": "",
    "DMARC": "_dmarc.",
    "MX": "",
    "MTA-STS": "_mta-sts.",
    "TLS-RPT": "_smtp._tls.",
}
VERSIONS = {
    "SPF": "v=spf1",
    "DMARC": "v=dmarc1",
    "MTA-STS": "v=stsv1",
    "TLS-RPT": "v=tlsrptv1",
}
KEYS = {"VirusTotal": "VT_API_KEY", "AlienVault OTX": "OTX_API_KEY"}
pool = ThreadPoolExecutor(max_workers=8)


class Unavailable(Exception):
    pass


def fetch(url, params=None, headers=None, xml=False, lines=False, limit=3_000_000):
    started = time.monotonic()
    with requests.get(
        url,
        params=params,
        headers=headers,
        timeout=(4, 18),
        allow_redirects=False,
        stream=True,
    ) as r:
        if r.status_code != 200:
            raise Unavailable(f"HTTP {r.status_code}")
        body = bytearray()
        for chunk in r.iter_content(65536):
            body.extend(chunk)
            if len(body) > limit or time.monotonic() - started > 25:
                raise Unavailable("response exceeded the size or time limit")
        if lines:
            return r.url, [
                json.loads(line) for line in body.splitlines() if line.strip()
            ]
        return r.url, ElementTree.fromstring(body) if xml else json.loads(body)


def record(url, subject, relation, obj, data):
    content = json.dumps(data, sort_keys=True, ensure_ascii=False)
    if not obj or len(content) > 64000 or len(str(obj)) > 8192 or len(url) > 4096:
        raise Unavailable("empty or oversized result")
    return url, subject, relation, str(obj), content


def dns(domain, label, selector=""):
    email = label in EMAIL or label == "DKIM"
    name = (
        selector + "._domainkey." if label == "DKIM" else EMAIL.get(label, "")
    ) + domain
    kind = label if label in DNS else "TXT"
    url, result = fetch("https://dns.google/resolve", {"name": name, "type": kind})
    status = result["Status"]
    if status not in (0, 3) or result.get("TC"):
        raise Unavailable(f"DNS status {status} or truncated answer")
    answers = []
    for answer in result.get("Answer", []):
        if answer["type"] != DNS[kind]:
            continue
        value = answer["data"]
        if kind == "TXT":
            value = value.strip('"').replace('" "', "")
        if label in VERSIONS and not re.match(
            re.escape(VERSIONS[label]) + r"(?:[;\s]|$)", value, re.I
        ):
            continue
        if label == "DKIM" and not re.search(r"(?:^|;)\s*p\s*=", value, re.I):
            continue
        if value:
            answers.append({"name": answer["name"], "value": value})
    relation = label if email else "DNS answer " + label
    if email:
        # One RRset per policy check makes conflicting SPF/DMARC records visible.
        values = sorted({a["value"] for a in answers})
        return [
            record(
                url,
                domain,
                relation,
                " | ".join(values) or "No matching record",
                {"query": name, "status": status, "values": values},
            )
        ]
    return [record(url, domain, relation, a["value"], a) for a in answers]


def registration(domain):
    # Registry bases come exclusively from IANA, never from a target or redirect.
    _, bootstrap = fetch("https://data.iana.org/rdap/dns.json")
    bases = [
        b
        for tlds, urls in bootstrap["services"]
        if domain.split(".")[-1] in tlds
        for b in urls
        if re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9._/-]*)?", b)
    ]
    if not bases:
        raise Unavailable("no HTTPS registration service in IANA bootstrap")
    url, data = fetch(bases[0].rstrip("/") + "/domain/" + domain)
    if data["ldhName"].lower() != domain:
        raise Unavailable("registration did not match the domain")
    selected = {k: data[k] for k in ("ldhName", "handle", "status") if k in data}
    selected["events"] = [
        {k: event[k] for k in ("eventAction", "eventDate")}
        for event in data.get("events", [])
    ]
    return [
        record(
            url, domain, "registration record", data.get("handle") or domain, selected
        )
    ]


def certificates(domain):
    url, data = fetch(
        "https://crt.sh/", {"q": domain, "output": "json"}, limit=8_000_000
    )
    if not isinstance(data, list):
        raise Unavailable("unexpected certificate response")
    records = []
    for item in data:
        if domain not in item["name_value"].lower().splitlines():
            continue
        selected = {
            k: item[k] for k in ("id", "issuer_name", "not_before", "not_after")
        }
        selected["domain"] = domain
        records.append(
            record(url, domain, "certificate record", f"CT {item['id']}", selected)
        )
        if len(records) == 50:
            break
    return records


def network(target, kind):
    endpoint = "network-info" if kind == "ip" else "as-overview"
    url, data = fetch(
        f"https://stat.ripe.net/data/{endpoint}/data.json", {"resource": target}
    )
    if data["status"] != "ok":
        raise Unavailable("no RIPE result")
    attrs = data["data"]
    if kind == "asn":
        return (
            [
                record(
                    url,
                    target,
                    "AS holder",
                    attrs["holder"],
                    {k: attrs.get(k) for k in ("holder", "announced", "resource")},
                )
            ]
            if attrs.get("holder")
            else []
        )
    return [
        record(
            url,
            target,
            "origin ASN",
            "AS" + str(n),
            {"prefix": attrs["prefix"], "asn": n},
        )
        for n in attrs["asns"]
    ]


# Cache the public feed, never tenant queries or matches.
_feed_lock = Lock()
_feeds = {}


def drop_check(target):
    address = ipaddress.ip_address(target)
    version = address.version
    url = f"https://www.spamhaus.org/drop/drop_v{version}.json"
    with _feed_lock:
        if version not in _feeds or _feeds[version][0] < time.monotonic():
            _, rows = fetch(url, lines=True)
            meta = rows.pop()
            if meta["type"] != "metadata" or not rows or meta["records"] != len(rows):
                raise Unavailable("incomplete DROP feed")
            networks = [(ipaddress.ip_network(r["cidr"]), r["sblid"]) for r in rows]
            _feeds[version] = (time.monotonic() + 3600, networks, meta)
        _, networks, meta = _feeds[version]
    matches = [ref for net, ref in networks if address in net]
    return [
        record(
            url,
            target,
            "Spamhaus DROP reputation",
            "Listed" if matches else "No match",
            {
                "feed": meta,
                "references": matches,
                "scope": "Network list only. Absence does not imply safety.",
            },
        )
    ]


def reputation(target, kind, name):
    key = KEYS[name]
    token = os.getenv(key, "").strip()
    if not token:
        raise Unavailable("configure " + key)
    if name == "VirusTotal":
        category = "domains" if kind == "domain" else "ip_addresses"
        url, data = fetch(
            f"https://www.virustotal.com/api/v3/{category}/{target}",
            headers={"x-apikey": token},
        )
        attrs = data["data"]["attributes"]
        selected = {
            k: attrs[k]
            for k in ("last_analysis_stats", "reputation", "last_analysis_date")
            if k in attrs
        }
        stats = attrs["last_analysis_stats"]
        summary = f"{stats['malicious']} malicious verdicts of {sum(stats.values())}"
    else:
        category = (
            "domain"
            if kind == "domain"
            else "IPv" + str(ipaddress.ip_address(target).version)
        )
        url, data = fetch(
            f"https://otx.alienvault.com/api/v1/indicators/{category}/{target}/general",
            headers={"X-OTX-API-KEY": token},
        )
        selected = {"pulse_count": int(data["pulse_info"]["count"])}
        summary = f"{selected['pulse_count']} OTX pulses"
    return [record(url, target, name + " reputation", summary, selected)]


def corporate(query):
    url, data = fetch(
        "https://api.gleif.org/api/v1/lei-records",
        {"filter[entity.legalName]": query, "page[size]": 10},
    )
    records = []
    for item in data["data"]:
        entity = item["attributes"]["entity"]
        name = entity["legalName"]["name"]
        records.append(
            record(
                url,
                name,
                "Legal Entity Identifier",
                item["id"],
                {
                    "legalName": name,
                    "status": entity["status"],
                    "jurisdiction": entity.get("jurisdiction"),
                    "lei": item["id"],
                },
            )
        )
    return records


def news(query, section):
    _, xml = fetch(f"https://feeds.bbci.co.uk/news/{section}/rss.xml", xml=True)
    results = []
    for item in xml.findall("./channel/item"):
        title = item.findtext("title", "")
        url = item.findtext("link", "")
        summary = item.findtext("description", "")
        if (
            re.search(
                r"(?<!\w)" + re.escape(query) + r"(?!\w)", title + " " + summary, re.I
            )
            and urlsplit(url).scheme == "https"
        ):
            results.append(
                record(
                    url,
                    query,
                    "BBC " + section + " mention",
                    title,
                    {
                        "title": title,
                        "published": item.findtext("pubDate"),
                        "matched": query,
                        "summary": summary,
                    },
                )
            )
    return results[:15]


def public_ip(value):
    try:
        ip = ipaddress.ip_address(value)
        if ip.is_global and not ip.is_multicast and "%" not in value:
            return str(ip)
    except ValueError:
        pass
    raise ValueError("Enter a globally routable IP address")


def jobs(kind, value, options):
    tasks = []
    if kind in ("domain", "email", "certificate"):
        value = domain_name(value)
        if kind == "domain":
            tasks.extend([("DNS " + k, dns, value, k) for k in DNS])
            tasks.append(("Registration", registration, value))
        if kind == "email" or options.get("email") is True:
            selector = options.get("selector", "")
            if selector and (
                not isinstance(selector, str)
                or not re.fullmatch("[a-zA-Z0-9_-]{1,63}", selector)
            ):
                raise ValueError("Enter a single DKIM selector")
            tasks.extend(
                [
                    (label, dns, value, label)
                    for label in EMAIL
                    if kind != "domain" or label != "MX"
                ]
            )
            if selector:
                tasks.append(("DKIM", dns, value, "DKIM", selector))
        if kind == "domain" and not options.get("email"):
            tasks.append(("DMARC", dns, value, "DMARC"))
        if kind == "certificate" or options.get("certificates") is True:
            tasks.append(("Certificate transparency", certificates, value))
    elif kind in ("ip", "asn"):
        if kind == "ip":
            value = public_ip(value)
        else:
            match = re.fullmatch(r"(?:AS)?([1-9]\d{0,9})", value, re.I)
            if not match or int(match[1]) >= 4294967295:
                raise ValueError("Enter an ASN such as AS15169")
            value = "AS" + match[1]
        tasks.append(("RIPEstat", network, value, kind))
    elif kind in ("company", "news"):
        if len(value) < 2 or len(value) > 120:
            raise ValueError("Use 2–120 characters")
        if kind == "company":
            tasks.append(("GLEIF", corporate, value))
        else:
            tasks.extend(
                [("BBC " + s, news, value, s) for s in ("business", "technology")]
            )
    else:
        raise ValueError("Unknown collection type")
    if kind in ("domain", "ip") and options.get("reputation") is True:
        tasks.extend([(name, reputation, value, kind, name) for name in KEYS])
    if kind == "ip" and options.get("drop") is True:
        tasks.append(("Spamhaus DROP", drop_check, value))
    return tasks


def collect(kind, value, options):
    futures = [
        (name, pool.submit(fn, *args)) for name, fn, *args in jobs(kind, value, options)
    ]
    records, errors, empty = [], [], []
    deadline = time.monotonic() + 55
    for name, future in futures:
        try:
            batch = future.result(timeout=max(0, deadline - time.monotonic()))
            records.extend(batch)
            if not batch:
                empty.append(name)
        except Unavailable as exc:
            errors.append(f"{name} • {exc}")
        except (requests.RequestException, TimeoutError):
            future.cancel()
            errors.append(f"{name} • service unavailable or timed out")
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            ElementTree.ParseError,
            IndexError,
            OverflowError,
            RecursionError,
        ):
            errors.append(f"{name} • unexpected provider response")
    return records, errors, empty
