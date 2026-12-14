"""All report formats consume a single, integrity-checked case snapshot."""

import csv
import io
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate

from engine import now

FONTS = Path(reportlab.__file__).parent / "fonts"
for name, file in (("Vera", "Vera.ttf"), ("VeraBold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))

LIMITS = "Public records can be incomplete or stale. An association does not establish ownership or intent. Confidence is an analyst judgment. Hashes check stored records against a local baseline. They cannot authenticate sources or prove chain of custody."


def citations(row):
    return ", ".join(f"E{ref}" for ref in row["refs"])


def sections(data):
    case = data["case"]
    records = data["evidence"]
    yield "title", case["title"]
    yield (
        "detail",
        f"Case {case['id']}   /   {len(records)} records   /   {len(data['findings'])} findings   /   {now()[:19]} UTC",
    )
    if any(e["source"].startswith("synthetic:") for e in records):
        yield "alert", "Contains synthetic training material."
    if any(not r["valid"] for r in records + data["findings"]):
        yield (
            "alert",
            "Integrity warning. Review mismatches before relying on this report.",
        )
    yield "heading", "Intelligence question"
    yield "text", case["question"]
    yield "heading", "Analyst findings"
    if not data["findings"]:
        yield "text", "No analyst findings recorded."
    for row in data["findings"]:
        yield "text", row["claim"]
        yield (
            "detail" if row["valid"] else "alert",
            f"{row['confidence']} confidence   /   {citations(row)}"
            + ("" if row["valid"] else "   /   Check citations"),
        )
    if data["insights"]:
        yield "heading", "Automated observations for review"
        for row in data["insights"]:
            yield "text", row["title"] + " — " + row["claim"]
            yield "detail", citations(row)
    yield "heading", "Evidence inventory"
    if not records:
        yield "text", "No evidence recorded."
    for e in records:
        yield "label", f"E{e['id']}   /   {e['relation']}"
        yield "text", f"{e['subject']} → {e['object']}"
        yield "detail", e["source"] + "   /   " + e["collected"]
        yield (
            "detail" if e["valid"] else "alert",
            ("Intact" if e["valid"] else "MISMATCH")
            + "   /   SHA-256   "
            + e["sha256"],
        )
    yield "heading", "Limitations"
    yield "text", LIMITS


def markdown(data):
    prefixes = {"heading": "## ", "title": "# ", "label": "### ", "alert": "WARNING • "}
    return "\n\n".join(
        prefixes.get(kind, "")
        + re.sub(r"([\\`*_<>\[\]#!|])", r"\\\1", line.replace("\n", " "))
        for kind, line in sections(data)
    )


def pdf(data):
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=48,
        rightMargin=48,
        topMargin=80,
        bottomMargin=68,
        title="ShadowIntel | Investigation report",
        author="ShadowIntel",
    )
    navy = "#142741"
    blue = "#1952BD"
    styles = {}
    for kind, size, color, bold in (
        ("title", 22, navy, True),
        ("heading", 14, blue, True),
        ("text", 10, navy, False),
        ("detail", 8, "#405570", False),
        ("label", 10, navy, True),
        ("alert", 10, "#A51D32", True),
    ):
        styles[kind] = ParagraphStyle(
            kind,
            fontName="VeraBold" if bold else "Vera",
            fontSize=size,
            leading=size * 1.45,
            spaceBefore=12 if bold else 0,
            spaceAfter=5,
            keepWithNext=kind in ("heading", "label"),
        )
        styles[kind].textColor = colors.HexColor(color)

    def furniture(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(navy))
        canvas.rect(0, A4[1] - 54, A4[0], 54, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("VeraBold", 13)
        canvas.drawString(54, A4[1] - 34, "ShadowIntel")
        canvas.setFont("Vera", 9)
        canvas.drawRightString(A4[0] - 54, A4[1] - 33, "INVESTIGATION REPORT")
        canvas.setFillColor(colors.HexColor(navy))
        canvas.drawString(
            54, 35, f"CASE {data['case']['id']}    /    FOR INTERNAL REVIEW"
        )
        canvas.drawRightString(A4[0] - 54, 35, f"Page {doc.page}")
        canvas.restoreState()

    story = [
        Paragraph(escape(line).replace("\n", "<br/>"), styles[k])
        for k, line in sections(data)
    ]
    doc.build(story, onFirstPage=furniture, onLaterPages=furniture)
    return out.getvalue()


def spreadsheet(data):
    out = io.StringIO(newline="")
    columns = [
        "type",
        "case_id",
        "id",
        "created",
        "subject",
        "relation",
        "object",
        "source",
        "content",
        "sha256",
        "fingerprint",
        "origin",
        "valid",
        "confidence",
        "refs",
    ]
    writer = csv.DictWriter(out, columns, extrasaction="ignore")
    writer.writeheader()

    def cell(value):
        # Spreadsheet programs may evaluate cells even when quoted.
        if isinstance(value, str) and re.match(r"^[\s\ufeff]*[=+@\-]", value):
            return "'" + value
        return value

    case = data["case"]
    writer.writerow(
        {
            "type": "case",
            "case_id": case["id"],
            "subject": cell(case["title"]),
            "content": cell(case["question"]),
            "created": case["created"],
        }
    )
    for name in ("findings", "insights", "evidence"):
        for entry in data[name]:
            row = {**entry, "type": name, "case_id": case["id"]}
            if name != "evidence":
                row.update(
                    content=entry["claim"],
                    refs=citations(entry),
                    subject=entry.get("title"),
                )
            if name == "evidence":
                row["created"] = entry["collected"]
            writer.writerow({k: cell(v) for k, v in row.items()})
    return out.getvalue().encode("utf-8-sig")


EXPORTS = {
    "pdf": ("application/pdf", pdf),
    "csv": ("text/csv", spreadsheet),
    "md": ("text/markdown", lambda data: markdown(data).encode()),
    "json": ("application/json", lambda data: json.dumps(data, indent=2).encode()),
}
