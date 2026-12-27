"""Compare normalized simulator or PLC exports against a scan-indexed requirement table."""
import csv,itertools,re
from decimal import Decimal,InvalidOperation
from caseio import check,fields,run,sha,scalar
from plc_io import export_csv

def number(s):
    text=s.strip().casefold()
    if text in ("true","false"): return Decimal(int(text=="true"))
    check(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]{1,3})?",text)
          and len(text)<=32,"expected numeric or boolean trace value")
    try: val=Decimal(text)
    except InvalidOperation: raise ValueError("invalid trace number")
    check(val.is_finite(),"invalid trace number")
    return val

def rows(path,required=None):
    with path.open(encoding="utf-8-sig",newline="") as f:
        r=csv.DictReader(f,strict=True)
        keys=r.fieldnames
        check(keys and len(keys)==len(set(keys)) and all(k.strip() for k in keys),"blank or duplicate column")
        if required is not None: check(set(required)<=set(keys),"missing columns "+str(sorted(set(required)-set(keys))))
        yield keys
        for record in r:
            check(None not in record and None not in record.values(),"wrong trace width")
            yield record

def solve(c,out,base):
    """Supply expected and observed CSV paths, optional canonical-to-observed columns and signal tolerances."""
    fields(c,"expected observed","columns abs_tol")
    e=(base/c["expected"]).resolve(); a=(base/c["observed"]).resolve()
    check(e.is_file() and a.is_file() and not e.samefile(a),"supply two distinct trace files")
    before=[sha(e),sha(a)]
    er=rows(e,["scenario","scan"]); keys=next(er)
    signals=[k for k in keys if k not in ("scenario","scan")]
    remap=c.get("columns",{}); tol=c.get("abs_tol",{})
    check(signals and isinstance(remap,dict) and set(remap)<=set(keys) and
          isinstance(tol,dict) and set(tol)<=set(signals),"check trace column mapping and tolerance keys")
    names={k:remap.get(k,k) for k in keys}
    check(all(isinstance(v,str) and v.strip() for v in names.values()) and len(set(names.values()))==len(keys),"invalid or aliased column")
    ar=rows(a,names.values()); observed_keys=next(ar)
    limits={k:Decimal(str(scalar(tol.get(k,0)))) for k in signals}
    check(all(v>=0 for v in limits.values()),"tolerance cannot be negative")
    n=0; errors=0; failed=set(); scenarios=set(); last=None
    maxima={k:Decimal(0) for k in signals}
    def diffs():
        nonlocal n,errors,last
        for ref,act in itertools.zip_longest(er,ar):
            check(ref is not None and act is not None,"trace row count differs")
            case=ref["scenario"]; scan=ref["scan"]
            check(case.strip() and case==act[names["scenario"]] and scan==act[names["scan"]],f"unaligned trace at data row {n+1}")
            if last!=case:
                check(case not in scenarios,"non-contiguous scenario")
                scenarios.add(case); last=case; index=0
            check(scan==str(index),f"missing or duplicated scan at data row {n+1}")
            index+=1; n+=1
            for k in signals:
                x=ref[k]; y=act[names[k]]
                diff=abs(number(x)-number(y)); maxima[k]=max(maxima[k],diff)
                if diff>limits[k]:
                    errors+=1; failed.add(case)
                    yield dict(scenario=case,scan=scan,signal=k,expected=x,observed=y,absolute_error=str(diff))
    export_csv(out/"differences.csv","scenario scan signal expected observed absolute_error".split(),diffs())
    check(n>0 and before==[sha(e),sha(a)],"empty or changed trace")
    return dict(status="TRACE_MISMATCH" if errors else "TRACE_MATCH",scenarios=len(scenarios),scans=n,
                signal_count=len(signals),mismatch_count=errors,failed_scenarios=sorted(failed),
                max_abs_error={k:str(v) for k,v in maxima.items()},ignored_observed_columns=sorted(set(observed_keys)-set(names.values())),
                expected_sha256=before[0],observed_sha256=before[1],
                scope="Equality of supplied aligned data within declared tolerances. Confirm origin and independent acquisition separately.")

if __name__=="__main__": run(solve)
