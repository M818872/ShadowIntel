from flask import Flask,render_template,request,jsonify,send_file
from engine import connect,create_case,rows,add_evidence,add_finding,collect,demo,report
from intel import certificates,pdf_report,overview
import io
app=Flask(__name__)
app.config["MAX_CONTENT_LENGTH"]=1024*1024
@app.before_request
def guard():
    if request.method=="POST" and (request.headers.get("X-ShadowIntel")!="local" or not request.is_json):
        return jsonify(error="Invalid request"),403
@app.route("/")
def home():
    return render_template("workspace.html")
@app.route("/api/cases",methods=["GET","POST"])
def cases():
    with connect() as db:
        if request.method=="POST":
            data=request.json
            try: return jsonify(id=demo(db) if data.get("demo") else create_case(db,data.get("title",""),data.get("question","")))
            except ValueError as e: return jsonify(error=str(e)),400
        return jsonify([dict(r) for r in db.execute("SELECT * FROM cases ORDER BY id DESC")])
@app.route("/api/cases/<int:cid>",methods=["GET","POST"])
def case(cid):
    with connect() as db:
        c=db.execute("SELECT * FROM cases WHERE id=?",(cid,)).fetchone()
        if not c:return jsonify(error="Case not found"),404
        if request.method=="POST":
            d=request.json
            try:
                if d.get("action")=="collect":
                    records,errors=collect(d["domain"])
                    for record in records:add_evidence(db,cid,*record)
                    return jsonify(saved=len(records),errors=errors)
                if d.get("action")=="finding":
                    add_finding(db,cid,d["claim"],d["confidence"],d["refs"])
                elif d.get("action")=="evidence":
                    fields=[d[k] for k in ("source","subject","relation","object","content")]
                    if not all(isinstance(v,str) and v.strip() for v in fields):raise ValueError("All fields required")
                    add_evidence(db,cid,*fields)
                else:return jsonify(error="Unknown action"),400
            except (ValueError,KeyError,TypeError) as e:return jsonify(error=str(e)),400
        evidence=rows(db,"evidence",cid)
        return jsonify(case=dict(c),evidence=evidence,findings=rows(db,"findings",cid),stats=overview(evidence))
@app.route("/api/cases/<int:cid>/report")
def export(cid):
    with connect() as db:
        if not db.execute("SELECT 1 FROM cases WHERE id=?",(cid,)).fetchone():return jsonify(error="Case not found"),404
        return send_file(io.BytesIO(pdf_report("ShadowIntel | Intelligence report",report(db,cid))),mimetype="application/pdf",as_attachment=True,download_name=f"case-{cid}.pdf")
if __name__=="__main__":
    app.run(host="127.0.0.1",port=8080,debug=False)
