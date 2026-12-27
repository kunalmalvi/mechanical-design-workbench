"""Trace design requirements, verified evidence and unresolved actions without a composite risk score."""
from html import escape
from caseio import check,fields,run,sha
from dfx_common import output,txt,unique,rows
from review import table

DOMAINS={
    "manufacturing":"feature process capability inspection",
    "assembly":"joint sequence access error_prevention",
    "reliability":"failure_mode mission mechanism validation",
    "cost":"cost_driver volume price_basis sensitivity",
    "service":"task isolation access restoration",
    "safety":"phase hazard exposure consequence design_measure safeguarding residual_risk",
    "security":"asset boundary exposure consequence control recovery residual_risk",
    "usability":"role task context failure_effect"
}

def solve(c,out,base):
    """Use scope all for release reviews or name specific domains for a scoped investigation."""
    fields(c,"machine revision scope checks attachments")
    txt(c["machine"]); txt(c["revision"])
    scope=list(DOMAINS) if c["scope"]=="all" else rows(c["scope"])
    check(len(scope)==len(set(scope)) and set(scope)<=DOMAINS.keys(),"check DfX scope")
    files=c["attachments"]
    check(isinstance(files,dict),"map evidence IDs to local files")
    hashes={}; seen=set()
    for k,v in files.items():
        unique(k,seen); p=base/txt(v)
        check(p.is_file() and p.stat().st_size>0,"empty or missing evidence")
        hashes[k]=sha(p)
    seen=set(); ledger=[]; actions=[]; counts={}
    for d in scope: counts[d]=dict(total=0,verified=0,open=0,failed=0,unresolved=0)
    for item in rows(c["checks"]):
        core="id domain requirement basis criterion method owner"
        fields(item,core+" detail status","action due evidence reviewer finding links")
        for k in core.split(): txt(item[k])
        name=unique(item["id"],seen); d=item["domain"]; state=item["status"]
        check(d in scope and state in ("open","failed","verified"),"review domain or status")
        detail=item["detail"]; fields(detail,DOMAINS[d])
        for v in detail.values(): txt(v)
        evidence=item.get("evidence",{})
        check(isinstance(evidence,dict) and evidence.keys()<=files.keys(),"undeclared evidence")
        for v in evidence.values(): txt(v)
        links=item.get("links",[])
        check(isinstance(links,list) and all(txt(link) for link in links),"supply linked requirement or action IDs")
        if state in ("verified","failed"):
            check(evidence,"assessed result requires files and evidence locations")
            txt(item.get("reviewer")); txt(item.get("finding"))
        if state!="verified":
            txt(item.get("action")); txt(item.get("due"))
            actions.append({k:item[k] for k in ("id","domain","status","action","owner","due")})
        else:
            check(not item.get("action") and not item.get("due"),"split outstanding work into a separate open record")
        counts[d]["total"]+=1; counts[d][state]+=1
        ledger.append(dict(id=name,domain=d,status=state,requirement=item["requirement"],criterion=item["criterion"],
                           basis=item["basis"],method=item["method"],owner=item["owner"],reviewer=item.get("reviewer",""),
                           finding=item.get("finding",""),action=item.get("action",""),due=item.get("due",""),
                           evidence=" | ".join(f"{k} @ {v}" for k,v in evidence.items()),links=" | ".join(links),
                           detail=" | ".join(f"{k} = {v}" for k,v in detail.items())))
    missing=[d for d in scope if not counts[d]["total"]]
    for d,v in counts.items():
        v["unresolved"]=v["open"]+v["failed"]+int(d in missing)
    summary=[dict(domain=k,**v) for k,v in counts.items()]
    output(out,"checks.csv",ledger); output(out,"coverage.csv",summary)
    if actions: output(out,"actions.csv",actions)
    for domain in scope:
        detail=[dict(id=x["id"],**x["detail"]) for x in c["checks"] if x["domain"]==domain]
        if detail: output(out,domain+".csv",detail)
    page="""<!doctype html><html lang="en"><meta charset="utf-8"><title>Design review</title>
    <style>body{font:15px/1.5 system-ui;margin:4vw;color:#102e40}h1{font-size:32px}h2{margin-top:30px}
    div{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;
    padding:9px;vertical-align:top;min-width:104px;max-width:380px;overflow-wrap:anywhere}
    th{background:#145854;color:white}tr:nth-child(even){background:#edf4f5}strong{color:#9f361b}</style><body>"""
    page+="<h1>"+escape(c["machine"])+" · "+escape(c["revision"])+"</h1>"
    page+="<p>Evidence register for the stated scope. Verify evidence, independence, residual risk and approvals separately.</p>"
    if missing: page+="<strong>Missing reviews for "+escape(", ".join(missing))+"</strong>"
    page+=table("Coverage",summary)+table("Outstanding actions",actions)+table("Review records",ledger)
    (out/"review.html").write_text(page+"</body></html>",encoding="utf8")
    return dict(machine=c["machine"],revision=c["revision"],scope=scope,domains=counts,
                missing_domains=missing,out_of_scope=sorted(DOMAINS.keys()-set(scope)),
                unresolved_count=len(actions)+len(missing),open_ids=[r["id"] for r in actions],
                unresolved_safety_security_ids=[r["id"] for r in actions if r["domain"] in ("safety","security")],
                evidence_sha256=hashes,
                limitation="File and record completeness only. No automated engineering judgement, certification or authority to release.")

if __name__=="__main__": run(solve)
