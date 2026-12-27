"""Reconcile exploded quantities to operations, compute work content and estimate cost at specified volumes."""
from collections import Counter
from decimal import Decimal,ROUND_CEILING
from graphlib import TopologicalSorter
from caseio import fields,check,count,run,sha,load,scalar
from dfx_common import output,txt,nn,rows,unique,fraction

def money(x):
    return Decimal(str(nn(x)))

def parts(c,base):
    check(("bom_run" in c)!=("parts" in c),"give exactly one of bom_run or parts")
    if "parts" in c: return rows(c["parts"])
    p=base/c["bom_run"]
    m=load(p/"manifest.json")
    check(m["solver"]=="reconcile.py" and not (p/"FAILED.json").exists(),"require a reconciled BOM")
    for k in ["case.json","result.json","master_bom.csv"]:
        check(sha(p/k)==m["files_sha256"][k],"changed BOM artifact "+k)
    r=load(p/"result.json")
    check(r["issue_count"]==0 and r["currency"]==c["currency"],"resolve BOM issues and currency")
    return [dict(id=a["id"],qty=a["qty"],unit_cost=a.get("unit_cost"),
                 basis=a.get("cost_basis","Price unresolved")) for a in rows(load(p/"case.json")["items"])]

def solve(c,out,base):
    """Check consumption, assembly constraints and costs per accepted unit. All rates share one currency."""
    fields(c,"basis currency operations batch_starts volumes yield_fraction fixed_cost",
           "bom_run parts target_cost lifecycle fasteners retain")
    txt(c["basis"]); cur=txt(c["currency"])
    check(cur.isalpha() and cur.isupper() and len(cur)==3,"specify one three-letter currency")
    ids=set(); qty={}; unpriced=[]; material=Decimal(0); content=[]
    retain=c.get("retain",{})
    check(isinstance(retain,dict),"retain maps part IDs to reasons for separation")
    for part in parts(c,base):
        fields(part,"id qty unit_cost basis")
        k=unique(part["id"],ids); qty[k]=count(part["qty"],1,10**9); txt(part["basis"])
        amount=None
        if part["unit_cost"] is None: unpriced.append(k)
        else:
            amount=money(part["unit_cost"])*qty[k]; material+=amount
        content.append(dict(part,line_cost=amount,retain=txt(retain[k]) if k in retain else "Review separation"))
    fast=c.get("fasteners",[])
    check(isinstance(fast,list) and len(set(fast))==len(fast) and set(fast)<=qty.keys() and retain.keys()<=qty.keys(),"unknown or duplicate part reference")
    ids=set(); used=Counter(); ops={}; graph={}; stations=Counter(); tools=set(); axes=set()
    variable=Decimal(0); setup=Decimal(0); asm=0; times=[]; bykind=Counter(); station_setup=Counter()
    for op in rows(c["operations"]):
        fields(op,"id stage station after consumes time_s setup_min rate_h basis","tool direction")
        k=unique(op["id"],ids); ops[k]=op
        check(op["stage"] in ("make","assemble","inspect","pack"),"unsupported stage")
        txt(op["station"]); txt(op["basis"])
        after=op["after"]
        check(isinstance(after,list) and len(set(after))==len(after),"supply unique predecessor IDs")
        graph[k]=after
        check(isinstance(op["consumes"],dict),"map consumed part IDs to quantities once at first use")
        for key,v in op["consumes"].items():
            check(key in qty,"unknown BOM item "+key)
            used[key]+=count(v,1,10**9)
        if "tool" in op: tools.add(txt(op["tool"]))
        sec=scalar(op["time_s"],0); stations[op["station"]]+=sec
        if op["stage"]=="assemble":
            asm+=sec
            axes.add(txt(op.get("direction")))
            txt(op.get("tool"))
        rate=money(op["rate_h"])
        a=rate*money(sec)/3600; b=rate*money(op["setup_min"])/60
        station_setup[op["station"]]+=op["setup_min"]*60
        variable+=a; setup+=b; bykind[op["stage"]]+=a
    check(all(set(v)<=ops.keys() for v in graph.values()),"unknown operation predecessor")
    ordered=list(TopologicalSorter(graph).static_order())
    ends={}; longest={}
    for k in ordered:
        op=ops[k]
        prev=max(op["after"],key=ends.get,default=None)
        start=ends[prev] if prev else 0
        ends[k]=start+op["time_s"]; longest[k]=(longest[prev] if prev else [])+[k]
        times.append(dict(id=k,stage=op["stage"],station=op["station"],after=" ".join(op["after"]),
                          tool=op.get("tool",""),direction=op.get("direction",""),start_lb_s=start,
                          finish_lb_s=ends[k],time_s=op["time_s"],setup_min=op["setup_min"],
                          variable_cost=money(op["rate_h"])*money(op["time_s"])/3600,basis=op["basis"]))
    gaps={k:qty[k]-used[k] for k in qty if used[k]!=qty[k]}
    output(out,"routing.csv",times); output(out,"parts.csv",content)
    batch=count(c["batch_starts"],1,10**9); y=Decimal(str(fraction(c["yield_fraction"])))
    fixed=money(c["fixed_cost"]); target=money(c["target_cost"]) if "target_cost" in c else None
    life=None
    if "lifecycle" in c:
        lc=c["lifecycle"]; fields(lc,"years discount_rate annual_cost terminal_net_cost basis")
        yrs=count(lc["years"],1,1000); disc=1+money(lc["discount_rate"]); annual=money(lc["annual_cost"])
        life=sum(annual/disc**j for j in range(1,yrs+1))+Decimal(str(scalar(lc["terminal_net_cost"])))/disc**yrs
        txt(lc["basis"])
    estimates=[]; vols=rows(c["volumes"])
    check(len(set(vols))==len(vols),"duplicate volume")
    for n in vols:
        count(n,1,10**12)
        starts=Decimal(n)/y
        batches=int((starts/batch).to_integral_value(rounding=ROUND_CEILING))
        known=(fixed+batches*setup+(material+variable)*starts)/n
        full=None if unpriced or gaps else known
        load={s:(seconds*float(starts)+station_setup[s]*batches)/n for s,seconds in stations.items()}
        bottleneck=max(load,key=load.get)
        estimates.append(dict(good_units=n,expected_starts=float(starts),planned_batches=batches,
            parts_per_good=float(material/y),processing_per_good=float(variable/y),setup_per_good=float(setup*batches/n),
            fixed_per_good=float(fixed/n),known_subtotal_per_good=float(known),unit_cost=float(full) if full is not None else None,
            target_margin=float(target-full) if target is not None and full is not None else None,
            lifecycle_pv=float(full+life) if full is not None and life is not None else None,
            limiting_station=bottleneck,max_station_s_per_good=load[bottleneck]))
    output(out,"cost_by_volume.csv",estimates)
    last=max(ends,key=ends.get)
    return dict(currency=cur,line_count=len(qty),part_count=sum(qty.values()),fastener_count=sum(qty[x] for x in fast) if "fasteners" in c else None,
                separation_review=sorted(qty.keys()-retain.keys()),tool_count=len(tools),assembly_directions=sorted(axes),
                assembly_work_s=asm,total_work_s=sum(stations.values()),precedence_lower_bound_s=ends[last],
                critical_path=longest[last],station_work_s=dict(stations),routing_discrepancies=gaps,
                routing_issue_count=len(gaps),missing_prices=unpriced,missing_price_count=len(unpriced),
                process_cost_per_start={k:float(v) for k,v in bykind.items()},volumes=estimates,
                scope="Uniform end-of-route yield, no salvage. Precedence is an unconstrained lower bound. One resource per station. Verify access, quotes, cost boundaries and actual capability.")

if __name__=="__main__": run(solve)
