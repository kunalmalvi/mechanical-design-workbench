"""Traceable DFMEA, standards and engineering property screening. No embedded ratings or material data."""
from html import escape
from caseio import run,fields,scalar,count,check,dump

def table(title,rows):
    if not rows: return ""
    s="<h2>"+escape(title)+"</h2><div><table><thead><tr>"
    cols=list(dict.fromkeys(k for r in rows for k in r))
    for col in cols: s+="<th>"+escape(col.replace("_"," ").capitalize())+"</th>"
    s+="</tr></thead><tbody>"
    for row in rows:
        s+="<tr>"
        for col in cols:
            val=escape(str(row.get(col,"")))
            s+="<td>"+val+"</td>"
        s+="</tr>"
    return s+"</tbody></table></div>"

def strings(row,names):
    for k in names.split(): check(isinstance(row[k],str) and row[k].strip(),f"missing text for {k}")

def solve(c,out,base):
    """Create a self-contained review register. Ranking inputs and references must come from actual project evidence."""
    fields(c,"project revision","risks rating_basis standards requirements materials")
    strings(c,"project revision")
    risks=[]; standards=[]; ids=set(); alerts=[]
    for row in c.get("risks",[]):
        core="id function mode effect cause prevention detection action owner due verification"
        fields(row,core+" safety_related","S O D evidence status")
        strings(row,core)
        check(row["id"] not in ids and type(row["safety_related"]) is bool,"check risk ID and safety flag")
        ids.add(row["id"]); r=dict(row)
        if any(k in row for k in "SOD"):
            strings(c,"rating_basis")
            r["RPN"]=count(row["S"],1,10)*count(row["O"],1,10)*count(row["D"],1,10)
        r.setdefault("status","open")
        check(r["status"] in ("open","planned","verified"),"invalid risk status")
        if r["status"]=="verified": strings(row,"evidence")
        if row["safety_related"] or row.get("S",0)>=9:
            alerts.append(row["id"])
        risks.append(r)
    for row in c.get("standards",[]):
        core="standard edition scope source status action"
        fields(row,core,"clause evidence")
        strings(row,core)
        check(row["status"] in ("candidate","applicable","excluded","evidence recorded"),"check standard status")
        if row["status"]=="evidence recorded": strings(row,"clause evidence")
        standards.append(row)
    req=c.get("requirements",{})
    check(bool(req)==bool(c.get("materials")),"material properties and limits must be supplied together")
    checks=[]; materials=[]; names=set()
    for name,rule in req.items():
        fields(rule,"unit","min max"); strings(rule,"unit")
        check("min" in rule or "max" in rule,"missing property bound")
        for k in ("min","max"):
            if k in rule: scalar(rule[k])
        if "min" in rule and "max" in rule: check(rule["min"]<=rule["max"],"reversed property bounds")
    for row in c.get("materials",[]):
        fields(row,"grade condition properties"); strings(row,"grade condition")
        key=(row["grade"],row["condition"])
        check(key not in names and set(row["properties"])<=set(req),"duplicate candidate or unknown property")
        names.add(key)
        state=set()
        for name,rule in req.items():
            prop=row["properties"].get(name)
            val=source="unknown"; flag="missing"
            if prop is not None:
                fields(prop,"value unit source"); strings(prop,"unit source")
                check(prop["unit"]==rule["unit"],"unit mismatch for "+name)
                val=scalar(prop["value"]); source=prop["source"]
                flag="within" if rule.get("min",val)<=val<=rule.get("max",val) else "outside"
            state.add(flag)
            checks.append(dict(grade=key[0],condition=key[1],property=name,unit=rule["unit"],
                         minimum=rule.get("min",""),maximum=rule.get("max",""),value=val,result=flag,source=source))
        materials.append(dict(grade=key[0],condition=key[1],screen="exclude" if "outside" in state else
                         "incomplete" if "missing" in state else "within stated bounds"))
    check(risks or standards or materials,"empty review")
    body="""<!doctype html><html lang="en"><meta charset="utf-8"><title>Engineering review</title>
    <style>body{font:15px/1.5 system-ui;margin:4vw;color:#18374a}h1{font-size:32px}h2{margin-top:34px}
    div{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;
    padding:10px;vertical-align:top;min-width:90px;overflow-wrap:anywhere;max-width:360px}
    th{background:#125661;color:white}tr:nth-child(even){background:#edf4f5}b{color:#973e18}
    </style><body>"""
    body+="<h1>"+escape(c["project"])+" · "+escape(c["revision"])+"</h1>"
    if risks:
        body+="<p><b>Safety or severity review</b> "+escape(", ".join(alerts) or "No flags supplied")+"</p>"
        body+="<p>Rating basis &nbsp; "+escape(str(c.get("rating_basis","Unscored")))+"</p>"
    body+="<p>Engineering review only. Confirm the underlying evidence, safety actions and governing requirements before release.</p>"
    body+=table("Design failure modes and actions",risks)+table("Standards applicability",standards)
    body+=table("Material screening",materials)+table("Property checks",checks)
    (out/"review.html").write_text(body+"</body></html>",encoding="utf8")
    return dict(safety_or_high_severity_ids=alerts,risks=risks,standards=standards,materials=materials,checks=checks,
                note="Reported evidence is user or analyst supplied. No automated approval or compliance inference.")

if __name__=="__main__": run(solve)
