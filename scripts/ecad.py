"""Collect actual KiCad schematic, board and parity rule-check evidence, including failures."""
import subprocess
from collections import Counter
from caseio import check,fields,load,run

def solve(c,out,base):
    """Inspect an existing KiCad design. No changes to schematic, board or rule settings."""
    fields(c,"","board schematic plot_layers")
    check(set(c)&{"board","schematic"},"supply board or schematic")
    version=subprocess.check_output(["kicad-cli","version"],text=True,timeout=30).strip()
    parity="schematic" in c and "board" in c
    if parity:
        check((base/c["board"]).resolve().with_suffix(".kicad_sch")== (base/c["schematic"]).resolve(),
              "KiCad parity needs same base path and stem")
    findings=[]; summary={}; ignores=0
    for key,group,op,suffix in (("schematic","sch","erc",".kicad_sch"),("board","pcb","drc",".kicad_pcb")):
        if key not in c: continue
        src=(base/c[key]).resolve()
        check(src.suffix==suffix and src.is_file(),"wrong or missing KiCad input")
        dst=out/(op+".json")
        args=["kicad-cli",group,op,"--format","json","--severity-all","--exit-code-violations","-o",str(dst.resolve())]
        if group=="pcb":
            args+=["--all-track-errors","--refill-zones"]
            if parity: args+=["--schematic-parity"]
        r=subprocess.run(args+[str(src)],timeout=180,text=True,capture_output=True)
        (out/(op+".log")).write_text(r.stdout+"\n"+r.stderr)
        check(r.returncode in (0,5) and dst.is_file(),"KiCad execution failed; inspect "+op+".log")
        report=load(dst)
        if group=="sch":
            check(report["sheets"],"empty schematic report")
            errors=[x for sheet in report["sheets"] for x in sheet["violations"]]
            buckets={"violations":errors}
        else:
            buckets={k:report[k] for k in ["violations","unconnected_items"]+(["schematic_parity"] if parity else [])}
        entries=[e for b in buckets.values() for e in b]
        check(r.returncode==0 or entries,"unparsed KiCad violations")
        ignores+=len(report.get("ignored_checks",[]))
        summary[op]=dict(exit_code=r.returncode,counts={k:len(v) for k,v in buckets.items()},
                         ignored_checks=report.get("ignored_checks",[]))
        findings.extend(entries)
    plots=[]
    if "plot_layers" in c:
        import re
        layers=c["plot_layers"]
        check("board" in c and isinstance(layers,list) and layers and len(set(layers))==len(layers)
              and all(re.fullmatch(r"[A-Za-z0-9._]+",name) for name in layers),"require explicit board layer list")
        folder=out/"review_plots"
        folder.mkdir()
        for mode,flags in [("gerbers",["--layers",",".join(layers),"--check-zones","--no-protel-ext"]),
                           ("drill",["--format","excellon","--excellon-units","mm","--excellon-separate-th"])]:
            args=["kicad-cli","pcb","export",mode,*flags,"-o",str(folder.resolve())+"/",str((base/c["board"]).resolve())]
            with (out/(mode+".log")).open("w") as log:
                subprocess.run(args,check=True,timeout=180,stdout=log,stderr=subprocess.STDOUT)
        plots=[f.name for f in sorted(folder.iterdir()) if f.is_file() and f.stat().st_size>0]
        gerbers=list(folder.glob("*.gbr"))
        check(len(gerbers)==len(layers) and all(b"M02" in f.read_bytes()[-200:] for f in gerbers),
              "incomplete Gerber set")
        check(any(name.endswith(".drl") for name in plots),"no drill files generated; verify drilling scope")
    return dict(review_plots=plots,kicad=version,parity_checked=parity,checks=summary,issue_count=len(findings),
                by_severity=dict(Counter(e.get("severity","unknown") for e in findings)),
                ignored_rule_count=ignores,
                scope="Inspect ignored checks, library and project configuration, component ratings and untested requirements separately.")

if __name__=="__main__": run(solve)
