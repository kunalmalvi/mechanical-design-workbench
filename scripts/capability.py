"""Process capability from measured rational subgroups, separate from simulated fit distributions."""
import csv,math
import numpy as np
from caseio import fields,check,run,scalar,sha

def solve(c,out,base):
    """Read actual measurements (group,value). Require evidence for stability and measurement quality."""
    fields(c,"measurements_csv unit limits stability_evidence measurement_evidence distribution_evidence")
    for k in ("unit","stability_evidence","measurement_evidence","distribution_evidence"):
        check(isinstance(c[k],str) and c[k].strip().lower() not in ("","none","tbd","n/a","unknown"),"missing "+k)
    lo,hi=[scalar(v) for v in c["limits"]]
    check(hi>lo,"limits reversed")
    groups={}
    src=base/c["measurements_csv"]
    with src.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        check(reader.fieldnames==["group","value"],"expected group,value headers")
        for r in reader:
            check(None not in r and r["group"].strip(),"invalid subgroup")
            groups.setdefault(r["group"],[]).append(scalar(float(r["value"])))
    check(len(groups)>=2 and min(map(len,groups.values()))>1,"need multiple subgroups of repeated measurements")
    x=np.concatenate(list(groups.values()))
    mean=x.mean(); total_sd=x.std(ddof=1)
    within=math.sqrt(sum(np.sum((np.array(v)-np.mean(v))**2) for v in groups.values())/(len(x)-len(groups)))
    check(within>0,"no observed within-group variation, check resolution")
    def indices(sd):
        return (hi-lo)/(6*sd),min(hi-mean,mean-lo)/(3*sd)
    cp,cpk=indices(within); pp,ppk=indices(total_sd)
    return dict(source_sha256=sha(src),n=len(x),groups=len(groups),unit=c["unit"],mean=mean,
                pooled_within_sigma=within,overall_sigma=total_sd,Cp=cp,Cpk=cpk,Pp=pp,Ppk=ppk,
                outside_count=int(((x<lo)|(x>hi)).sum()),
                scope="Conditional point estimates. Verify rational grouping, stability, normality, gauge suitability and sampling uncertainty independently.")

if __name__=="__main__": run(solve)
