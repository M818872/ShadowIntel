import json, hashlib, io
from collections import Counter
from engine import domain_name

def overview(evidence):
    return {"sources":len({e["source"] for e in evidence}),"entities":len({e[k] for e in evidence for k in ("subject","object")}),"types":dict(Counter(e["relation"] for e in evidence))}

def certificates(domain):
    import requests
    domain=domain_name(domain)
    r=requests.get("https://crt.sh/",params={"q":domain,"output":"json"},timeout=20,allow_redirects=False)
    r.raise_for_status()
    data=r.json()
    out=[]
    for item in data[:50]:
        names=[n for n in str(item.get("name_value","")).splitlines() if n==domain or n.endswith("."+domain)]
        if names:
            record={k:item.get(k) for k in ("id","issuer_name","not_before","not_after","name_value")}
            out.append((r.url,domain,"certificate record",str(item.get("id")),json.dumps(record,sort_keys=True)))
    return out

def image_metadata(raw):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        return {"format":im.format,"width":im.width,"height":im.height,"mode":im.mode,"sha256":hashlib.sha256(raw).hexdigest(),"exif_present":bool(im.getexif()),"note":"GPS and identifying EXIF fields intentionally omitted. Metadata alone cannot authenticate an image."}

def pdf_report(title,body):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from xml.sax.saxutils import escape
    buf=io.BytesIO()
    styles=getSampleStyleSheet()
    story=[Paragraph(escape(title),styles["Title"])]
    for line in body.splitlines():
        if line.strip():
            story.append(Paragraph(escape(line),styles["BodyText"]))
            story.append(Spacer(1,7))
    SimpleDocTemplate(buf).build(story)
    return buf.getvalue()
