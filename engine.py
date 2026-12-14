import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

def domain_name(value):
    value = value.strip().lower().rstrip(".")
    if len(value) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value):
        raise ValueError("Enter a public domain, e.g. example.org")
    return value

def digest(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def connect(path="shadowintel.db"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, title TEXT NOT NULL, question TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), source TEXT NOT NULL, subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL, content TEXT NOT NULL, collected TEXT NOT NULL, sha256 TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), claim TEXT NOT NULL, confidence TEXT NOT NULL, refs TEXT NOT NULL);
    """)
    db.execute("PRAGMA foreign_keys=ON")
    return db

def create_case(db,title,question):
    if not title.strip() or not question.strip():
        raise ValueError("Title and question are required")
    cur=db.execute("INSERT INTO cases(title,question) VALUES (?,?)",(title,question))
    db.commit()
    return cur.lastrowid

def add_evidence(db,case_id,source,subject,relation,obj,content):
    existing=db.execute("SELECT id FROM evidence WHERE case_id=? AND source=? AND subject=? AND relation=? AND object=? AND sha256=?",(case_id,source,subject,relation,obj,digest(content))).fetchone()
    if existing:return existing["id"]
    cur=db.execute("INSERT INTO evidence(case_id,source,subject,relation,object,content,collected,sha256) VALUES (?,?,?,?,?,?,?,?)",(case_id,source,subject,relation,obj,content,datetime.now(timezone.utc).isoformat(),digest(content)))
    db.commit()
    return cur.lastrowid

def rows(db,table,case_id):
    if table not in ("evidence","findings"):
        raise ValueError("Invalid table")
    return [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE case_id=? ORDER BY id",(case_id,))]

def add_finding(db,case_id,claim,confidence,refs):
    valid={r["id"] for r in rows(db,"evidence",case_id)}
    if not claim.strip() or confidence not in ("Low","Medium","High") or not refs or not set(refs)<=valid:
        raise ValueError("A finding needs valid case evidence and confidence")
    db.execute("INSERT INTO findings(case_id,claim,confidence,refs) VALUES (?,?,?,?)",(case_id,claim,confidence,json.dumps(refs)))
    db.commit()

def collect(domain):
    import requests
    domain=domain_name(domain)
    records=[]; errors=[]
    for kind in ("A","AAAA","MX","NS","TXT","CAA","DS"):
        try:
            url="https://dns.google/resolve"
            r=requests.get(url,params={"name":domain,"type":kind},timeout=8,allow_redirects=False)
            r.raise_for_status()
            data=r.json()
            if data.get("Status") != 0:
                errors.append(f"DNS {kind}: status {data.get('Status')}")
            for a in data.get("Answer",[]):
                records.append((r.url,domain,"DNS answer "+kind,str(a.get("data","")),json.dumps(a,sort_keys=True)))
        except (requests.RequestException,ValueError) as exc:
            errors.append(f"DNS {kind}: {exc}")
    try:
        r=requests.get("https://dns.google/resolve",params={"name":"_dmarc."+domain,"type":"TXT"},timeout=8,allow_redirects=False)
        r.raise_for_status()
        for a in r.json().get("Answer",[]):
            records.append((r.url,domain,"DMARC",str(a.get("data","")),json.dumps(a,sort_keys=True)))
    except (requests.RequestException,ValueError) as exc:
        errors.append(f"DMARC: {exc}")
    try:
        r=requests.get("https://rdap.org/domain/"+domain,timeout=10)
        r.raise_for_status()
        data=r.json()
        # Keep only non-personal registration metadata.
        selected={k:data[k] for k in ("ldhName","status","events","handle") if k in data}
        records.append((r.url,domain,"registration record",str(selected.get("ldhName",domain)),json.dumps(selected,sort_keys=True)))
    except (requests.RequestException,ValueError) as exc:
        errors.append(f"RDAP: {exc}")
    return records,errors

def demo(db):
    cid=create_case(db,"Demo: infrastructure verification","What can public records establish about demo.example?")
    a=add_evidence(db,cid,"synthetic://dns","demo.example","A","192.0.2.10",'{"A":"192.0.2.10"}')
    b=add_evidence(db,cid,"synthetic://archive","demo.example","historical A","192.0.2.10",'{"historical_A":"192.0.2.10"}')
    add_finding(db,cid,"Two simulated records associate the domain with the same documentation IP. Ownership and intent are unknown.","Medium",[a,b])
    return cid

def report(db,cid):
    case=db.execute("SELECT * FROM cases WHERE id=?",(cid,)).fetchone()
    lines=["# ShadowIntel intelligence report",case["title"],"## Intelligence question",case["question"],"## Analyst findings"]
    for f in rows(db,"findings",cid):
        lines.append(f"- {f['claim']} | Confidence: {f['confidence']} | Evidence IDs: {f['refs']}")
    lines.append("## Evidence inventory")
    for e in rows(db,"evidence",cid):
        lines.append(f"- E{e['id']}: {e['subject']} — {e['relation']} — {e['object']} | Source: {e['source']} | UTC: {e['collected']} | SHA-256: {e['sha256']} | Integrity: {digest(e['content'])==e['sha256']}")
    lines.extend(["## Limitations","Public records can be stale or incomplete. Shared infrastructure does not establish attribution. Synthetic sources are demonstration data. Confidence is an analyst judgment."])
    return "\n\n".join(lines)
