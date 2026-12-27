"""Reconcile a grouped manufacturing BOM with named CAD occurrences and source records."""
from decimal import Decimal
import csv, math
from collections import Counter
from caseio import check, fields, load, scalar, count, run, sha

def known(v):
    return isinstance(v,str) and v.strip().lower() not in ("","?","tbd","tbc","unknown","unspecified","-","todo","n/a")

def safe(x):
    return "'"+x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x

def solve(c,out,base):
    """Calculate missing, duplicated and unmodeled articles, mass and cost coverage."""
    fields(c,"cad_result currency items","catalog_file")
    src=base/c["cad_result"]; cad=load(src)
    parts=cad["parts"]
    check(parts and c["items"] and known(c["currency"]),"empty CAD, BOM or currency")
    catalog=load(base/c["catalog_file"]) if "catalog_file" in c else {}
    issues=[]; seen=Counter(); ids=set()
    mass=0.; cost=Decimal("0"); unpriced=[]; unweighed=[]; data=[]
    for d in c["items"]:
        fields(d,"id kind description qty occurrences",
               "drawing material stock treatment mpn manufacturer source unit_cost cost_basis density_kg_m3 unit_kg unmodeled_reason")
        key=d["id"]; kind=d["kind"]; occ=d["occurrences"]; qty=count(d["qty"],1,10**8)
        check(known(key) and key not in ids and known(d["description"]),"missing or repeated part ID")
        check(kind in ("make","buy","consumable") and isinstance(occ,list) and all(known(v) for v in occ),"invalid item")
        ids.add(key); seen.update(occ)
        def flag(note): issues.append(key+" | "+note)
        if occ and len(occ)!=qty: flag("CAD quantity does not match BOM")
        if not occ and not known(d.get("unmodeled_reason")): flag("explain absence from CAD")
        if kind=="make" and not occ: flag("manufactured item missing from CAD")
        required="drawing material stock treatment" if kind=="make" else "manufacturer mpn source"
        for k in required.split():
            if not known(d.get(k)): flag("missing "+k)
        if kind!="make":
            rec=catalog.get(key,{})
            if not all(known(rec.get(k)) and rec[k]==d.get(k) for k in ("mpn","manufacturer","source")):
                flag("catalog identity or evidence mismatch")
        if "unit_cost" in d:
            check(scalar(d["unit_cost"])>=0,"negative unit cost")
            amount=Decimal(str(d["unit_cost"]))*qty
            cost+=amount
            if not known(d.get("cost_basis")): flag("missing cost basis")
        else:
            unpriced.append(key); amount=""
        vols=[scalar(parts[o]["volume_mm3"],0) for o in occ if o in parts]
        if len(vols)>1 and not math.isclose(min(vols),max(vols),rel_tol=1.e-6): flag("unequal CAD volumes under one ID")
        check(not ("unit_kg" in d and "density_kg_m3" in d),"choose a single mass basis")
        weight=None
        if "unit_kg" in d: weight=scalar(d["unit_kg"],0)*qty
        elif "density_kg_m3" in d and len(vols)==qty:
            check(kind=="make","use actual catalog mass for purchased parts")
            weight=sum(vols)*scalar(d["density_kg_m3"],0)*1e-9
        if weight is None: unweighed.append(key)
        else: mass+=weight
        data.append(dict(d,occurrences=" | ".join(occ),line_kg=weight,line_cost=amount,currency=c["currency"]))
    missing=sorted(set(parts)-set(seen)); extra=sorted(set(seen)-set(parts))
    duplicate=sorted(k for k,v in seen.items() if v>1)
    for reason,names in (("missing from BOM",missing),("missing from CAD",extra),("multiple assignments",duplicate)):
        issues.extend(name+" | "+reason for name in names)
    manifest=src.with_name("manifest.json")
    if not manifest.is_file() or src.with_name("FAILED.json").exists(): issues.append("CAD run metadata missing or failed")
    else:
        m=load(manifest)
        if m["files_sha256"].get(src.name)!=sha(src): issues.append("CAD result modified")
        check(all(isinstance(o,str) and "/" not in o and "\\" not in o for o in parts),"invalid occurrence")
        for name in ["assembly.step"]+["parts/"+o+".step" for o in parts]:
            f=src.parent/name
            if not f.resolve().is_relative_to(src.parent.resolve()) or not f.is_file() or sha(f)!=m["files_sha256"].get(name):
                issues.append("unverified CAD output "+name)
    with (out/"master_bom.csv").open("w",encoding="utf-8-sig",newline="") as f:
        cols="id description kind qty occurrences drawing material stock treatment manufacturer mpn source density_kg_m3 unit_kg line_kg currency unit_cost line_cost cost_basis unmodeled_reason".split()
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader()
        for row in data: w.writerow({k:safe(v) for k,v in row.items()})
    return dict(issue_count=len(issues),issues=issues,cad_occurrences=len(parts),bom_lines=len(data),
                missing=missing,extra=extra,duplicate=duplicate,unpriced=unpriced,unweighed=unweighed,
                priced_subtotal=float(cost),currency=c["currency"],known_mass_kg=mass,
                total_cost=None if unpriced or issues else float(cost),
                total_mass_kg=None if unweighed or issues else mass,
                scope="Identity, coverage and arithmetic only. Confirm the source records and unmodeled scope independently.")

if __name__=="__main__": run(solve)
