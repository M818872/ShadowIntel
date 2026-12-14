"""Local-only file inspection and deterministic, cited review prompts."""

import hashlib
import io
import json
import math
import re
from collections import Counter, defaultdict

from PIL import Image


def overview(evidence):
    return {
        "sources": len({e["source"] for e in evidence}),
        "entities": len({e[k] for e in evidence for k in ("subject", "object")}),
        "types": dict(Counter(e["relation"] for e in evidence)),
    }


def file_metadata(raw):
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise ValueError("Choose a nonempty file up to 10 MiB")
    info = {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sha512": hashlib.sha512(raw).hexdigest(),
        "entropy_bits_per_byte": round(
            -sum(n / len(raw) * math.log2(n / len(raw)) for n in Counter(raw).values()),
            3,
        ),
    }
    if raw.startswith((b"\xff\xd8", b"\x89PNG", b"GIF8")) or (
        raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"
    ):
        try:
            with Image.open(
                io.BytesIO(raw), formats=["JPEG", "PNG", "GIF", "WEBP"]
            ) as im:
                if im.width * im.height > 20_000_000:
                    raise ValueError("Image exceeds 20 megapixels")
                info.update(
                    format=im.format,
                    width=im.width,
                    height=im.height,
                    mode=im.mode,
                    exif_present=bool(im.info.get("exif")),
                    icc_present=bool(im.info.get("icc_profile")),
                    note="Identifying EXIF fields and location omitted. Metadata alone cannot authenticate an image.",
                )
                im.load()
        except (
            OSError,
            SyntaxError,
            Image.DecompressionBombError,
            OverflowError,
        ) as exc:
            raise ValueError("Corrupt or oversized image") from exc
    else:
        signatures = {
            b"%PDF-": "PDF",
            b"PK\x03\x04": "ZIP container",
            b"\x1f\x8b": "Gzip",
            b"\x7fELF": "ELF",
            b"MZ": "DOS/Windows binary",
        }
        info["format"] = next(
            (fmt for prefix, fmt in signatures.items() if raw.startswith(prefix)),
            "Unknown binary",
        )
        if info["format"] == "Unknown binary" and b"\0" not in raw:
            try:
                info["lines"] = len(raw.decode("utf-8").splitlines())
                info["format"] = "UTF-8 text"
            except UnicodeError:
                pass
    return info


def policy(label, data):
    values = data["values"]
    if not values:
        return (
            "No matching record returned for "
            + data["query"]
            + ". Check the domain, parent policy and query time."
        )
    if label == "MX":
        if any(re.fullmatch(r"0\s+\.", v) for v in values):
            return (
                "Null MX advertises that this domain does not receive mail."
                if len(values) == 1
                else "Null MX conflicts with other MX records."
            )
        return f"{len(values)} mail exchange record(s) published. Delivery has not been tested."
    if len(values) > 1:
        return f"Multiple matching {label} policies. Review for conflicts."
    value = values[0].lower()
    if label == "SPF":
        match = re.search(r"(?:^|\s)([+?~-]?)all(?:\s|$)", value)
        if not match:
            return "No explicit all mechanism. Check redirects and includes."
        return {
            "-": "Hard fail",
            "~": "Soft fail",
            "?": "Neutral",
            "+": "Permits all senders",
            "": "Permits all senders",
        }[match[1]] + " for the SPF all mechanism. Includes were not expanded."
    tags = dict(pair.strip().split("=", 1) for pair in value.split(";") if "=" in pair)
    if label == "DMARC":
        mode = {
            "none": "Monitoring only",
            "quarantine": "Quarantine requested",
            "reject": "Rejection requested",
        }.get(tags.get("p"), "Missing or unrecognized policy")
        return mode + ". Check alignment and coverage before relying on enforcement."
    if label == "DKIM":
        return (
            ("Public key advertised" if tags.get("p") else "Empty or revoked key")
            + " at "
            + data["query"]
            + ". Message signatures were not checked."
        )
    return f"{label} DNS marker found. Transport enforcement is unverified."


def correlate(evidence):
    groups = defaultdict(list)
    shared = defaultdict(list)
    hints = []
    for e in reversed(evidence):
        if not e["valid"]:
            continue
        subject, label, obj = e["subject"], e["relation"], e["object"]
        if e["origin"] == "provider" and label in (
            "SPF",
            "DMARC",
            "DKIM",
            "MX",
            "MTA-STS",
            "TLS-RPT",
        ):
            hints.append(
                {
                    "title": subject + " · " + label,
                    "claim": policy(label, json.loads(e["content"])),
                    "refs": [e["id"]],
                }
            )
        if obj == "No matching record" or label.endswith(" reputation"):
            continue
        groups[subject, obj].append(e)
        if label in ("DNS answer A", "DNS answer AAAA", "origin ASN", "file SHA-256"):
            shared[label, obj].append(e)
    for (subject, obj), group in groups.items():
        if len({e["source"] for e in group}) > 1:
            hints.append(
                {
                    "title": "Repeated association",
                    "claim": f"{subject} → {obj} appears in multiple citations. Check source independence and dates.",
                    "refs": [e["id"] for e in group],
                }
            )
    for (label, obj), group in shared.items():
        if len({e["subject"] for e in group}) > 1:
            hints.append(
                {
                    "title": "Shared value",
                    "claim": f"Multiple subjects share {label} · {obj}. This does not establish common ownership.",
                    "refs": [e["id"] for e in group],
                }
            )
    return hints
