"""Service work, outage budgets and task-level usability evidence. Keep observations separate from projections."""
from statistics import fmean,median
import math
from caseio import check,fields,count,run,scalar
from dfx_common import txt,nn,rows,unique,fraction,lower_bound,output

def service(a,out):
    fields(a,"basis scheduled_h_year tasks","currency")
    txt(a["basis"])
    hours=scalar(a["scheduled_h_year"],0,8784.001)
    costed="currency" in a
    if costed:
        cur=txt(a["currency"]); check(len(cur)==3 and cur.isupper() and cur.isalpha(),"require currency")
    work=[]; seen=set(); active=events=wait=down=budget=labor=0.
    stages="diagnose_min isolate_min access_min replace_min restore_min verify_min"
    for t in rows(a["tasks"]):
        fields(t,"id kind basis evidence_type events_year crew wait_min outage_fraction "+stages,
               "labor_rate_h spares_per_event")
        key=unique(t["id"],seen); txt(t["basis"])
        check(t["kind"] in ("corrective","planned") and t["evidence_type"] in ("estimated","observed","simulated"),"classify task and evidence")
        n=scalar(t["events_year"],0); crew=count(t["crew"],1,10**5)
        tm=sum(nn(t[k]) for k in stages.split()); delay=nn(t["wait_min"])
        check(tm>0 and 0<=scalar(t["outage_fraction"])<=1,"check time or lost fraction")
        lost=(tm+delay)*t["outage_fraction"]; annual=lost*n/60; work_h=tm*crew*n/60
        if t["kind"]=="corrective":
            active+=tm*n; events+=n; wait+=delay*n
        labor+=work_h; down+=annual; expense=None
        if costed:
            expense=work_h*nn(t["labor_rate_h"])+nn(t["spares_per_event"])*n
            budget+=expense
        else: check(not {"labor_rate_h","spares_per_event"}.intersection(t),"supply currency")
        work.append(dict(id=key,kind=t["kind"],evidence_type=t["evidence_type"],events_year=n,active_min=tm,
                         elapsed_min=tm+delay,outage_min=lost,annual_outage_h=annual,annual_crew_h=work_h,
                         annual_direct_cost=expense,basis=t["basis"]))
    work.sort(key=lambda x:-x["annual_outage_h"])
    output(out,"service.csv",work)
    return dict(tasks=work,corrective_mean_active_min=active/events if events else None,
                corrective_mean_elapsed_min=(active+wait)/events if events else None,
                annual_outage_h=down,annual_crew_h=labor,currency=a.get("currency"),
                annual_direct_cost=budget if costed else None,unavailable_excess_h=max(0,down-hours),
                scheduled_availability=1-down/hours if down<=hours else None,
                non_observed_tasks=sum(x["evidence_type"]!="observed" for x in work),
                scope="Frequency-weighted estimate. Outages are additive within the scheduled window. Reconcile simultaneous, partial and off-shift work separately.")

def usability(u,out):
    fields(u,"context confidence tasks trials")
    txt(u["context"]); conf=scalar(u["confidence"],0,1)
    specs={}; groups={}; seen=set()
    for g in rows(u["tasks"]):
        fields(g,"id cohort task min_trials min_success max_p90_s min_rating basis")
        name=unique(g["id"],seen)
        for field in ("cohort","task","basis"): txt(g[field])
        count(g["min_trials"],1,10**8); fraction(g["min_success"]); scalar(g["max_p90_s"],0)
        check(1<=scalar(g["min_rating"])<=5,"use a 1 to 5 scale")
        specs[name]=g; groups[name]=[]
    attempts=set(); critical=[]; timed=[]
    check(isinstance(u["trials"],list),"trials must be a list")
    for x in u["trials"]:
        fields(x,"task_id participant completed helped time_s rating errors critical_errors observation")
        k=x["task_id"]; pair=(k,txt(x["participant"]).casefold())
        check(k in groups and pair not in attempts,"unlisted task or repeated participant within task")
        attempts.add(pair)
        check(type(x["completed"]) is bool and type(x["helped"]) is bool,"use boolean trial outcomes")
        scalar(x["time_s"],0); count(x["rating"],1,5); txt(x["observation"])
        err=count(x["errors"],0,10**7)
        if count(x["critical_errors"],0,err): critical.append(dict(task_id=k,participant=x["participant"],note=x["observation"]))
        ok=x["completed"] and not x["helped"] and not x["critical_errors"]
        if not ok or err: timed.append(x)
        groups[k].append(dict(x,success=ok))
    summary=[]
    for k,g in specs.items():
        records=groups[k]; n=len(records)
        times=sorted(x["time_s"] for x in records if x["success"])
        good=len(times); p90=times[math.ceil(.90*good)-1] if good else None
        lower=lower_bound(good,n,conf) if n else None
        rating=fmean(x["rating"] for x in records) if n else None
        serious=sum(x["critical_errors"] for x in records)
        if serious: status="CRITICAL"
        elif n<g["min_trials"]: status="INSUFFICIENT"
        elif good/n<g["min_success"] or p90 is None or p90>g["max_p90_s"] or rating<g["min_rating"]: status="MISSED"
        elif lower<g["min_success"]: status="UNPROVEN"
        else: status="WITHIN_TASK_LIMITS"
        summary.append(dict(task_id=k,cohort=g["cohort"],task=g["task"],status=status,trials=n,
                            unassisted_successes=good,success_fraction=good/n if n else None,lower_bound=lower,
                            helped=sum(x["helped"] for x in records),incomplete=sum(not x["completed"] for x in records),
                            errors=sum(x["errors"] for x in records),critical_errors=serious,
                            median_success_s=median(times) if times else None,p90_success_s=p90,mean_rating=rating))
    output(out,"usability.csv",summary)
    if timed: output(out,"task_findings.csv",timed)
    return dict(tasks=summary,confidence=conf,critical_observations=critical,critical_error_count=sum(r["critical_errors"] for r in summary),
                unresolved_tasks=sum(r["status"]!="WITHIN_TASK_LIMITS" for r in summary),
                scope="Per-task first attempts. The exact one-sided confidence limit assumes representative independent participants. Success timings are descriptive and exclude failures.")

def solve(c,out,base):
    """Supply service, usability or both with an explicit test context."""
    fields(c,"","service usability")
    check(c,"supply service or usability")
    return {k:fn(c[k],out) for k,fn in (("service",service),("usability",usability)) if k in c}

if __name__=="__main__": run(solve)
