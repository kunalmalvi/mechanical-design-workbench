"""Shared DfX validations, delimited output and one-sided binomial limits."""
import csv,math
from caseio import check,scalar

def txt(x):
    check(isinstance(x,str) and x.strip().lower() not in ("","-","?","tbd","unknown","none","n/a","todo","unassigned"),
          "supply a specific identifier, basis or observation")
    return x.strip()

def rows(x):
    check(isinstance(x,list) and x,"require a nonempty list")
    return x

def unique(x,seen):
    name=txt(x)
    check(name==x and name.casefold() not in seen,"duplicate or padded ID "+name)
    seen.add(name.casefold())
    return name

def nn(x):
    check(scalar(x)>=0,"negative value")
    return x

def fraction(x):
    check(0<scalar(x)<=1,"fraction must be in (0,1]")
    return x

def output(out,name,data):
    keys=list(dict.fromkeys(k for row in rows(data) for k in row))
    with (out/name).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=keys)
        writer.writeheader()
        for row in data:
            writer.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","@","+","-")) else v)
                             for k,v in row.items()})

def lower_bound(successes,total,confidence):
    from scipy.special import betaincinv
    check(0<=successes<=total and total>0,"invalid trial counts")
    scalar(confidence,0,1)
    if not successes: return 0.0
    p=float(betaincinv(successes,total-successes+1,1-confidence))
    check(math.isfinite(p),"binomial limit unavailable")
    return p
