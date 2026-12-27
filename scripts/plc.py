"""Build a cyclic FB, export the scan contract and run it on an offline MatIEC host."""
import os,shutil,subprocess,tempfile
from pathlib import Path
from caseio import check,run,sha
from plc_io import export_csv,audit
from plc_sequence import validate,render,vectors

def harness(inputs,outputs,typename):
    src=['#include <stdio.h>','#include "accessor.h"','#include "iec_std_lib.h"',
         'TIME __CURRENT_TIME;', 'BOOL __DEBUG;', '#include "POUS.h"','#include "POUS.c"',
         'int main(void) {',f'    {typename} fb;', '    int first, v;',
         '    while (scanf("%d",&first)==1) {',
         '        if(first){ fb=('+typename+'){0}; FB_MACHINESEQUENCE_init__(&fb,0); }']
    for x in inputs:
        src+=['        if(scanf("%d",&v)!=1) return 2;',f'        fb.{x.upper()}.value=v;']
    args=', '.join(f'(int)fb.{y.upper()}.value' for y in outputs)
    src+=['        FB_MACHINESEQUENCE_body__(&fb);','        printf("'+' '.join(['%d']*len(outputs))+'\\n", '+args+');',
          '        fflush(stdout);','    }','    return 0;','}']
    return "\n".join(src)+"\n"

def execute(out,inputs,outputs,cc,iec,lib,interactive=None):
    with (out/"build.log").open("w",encoding="utf-8") as log,tempfile.TemporaryDirectory() as tmp:
        def cmd(args,stream=None):
            print(" ".join(map(str,args)),file=log,flush=True)
            res=subprocess.run(args,cwd=out,input=stream,stdout=log if stream is None else subprocess.PIPE,
                               stderr=log,text=True,timeout=120)
            check(res.returncode==0,f"offline command failed ({Path(args[0]).name}), inspect build.log")
            return res.stdout
        cmd([iec,"-v"]); cmd([cc,"--version"])
        cmd([iec,"-I",lib,"-T",".","sequence.st"])
        pou=(out/"POUS.c").read_text()
        typename="FB_MACHINESEQUENCE_data__" if "FB_MACHINESEQUENCE_data__" in pou else "FB_MACHINESEQUENCE"
        (out/"scan.c").write_text(harness(inputs,outputs,typename))
        exe=Path(tmp)/"scan"
        cmd([cc,"-std=gnu11","-O0","-I",lib/"C","scan.c","-lm","-o",exe])
        if interactive is not None: return interactive(exe,log)
        return cmd([exe],(out/"stimulus.txt").read_text()).splitlines()

def solve(c,out,base):
    """Generate sequence.st and check every post-scan signal on an isolated MatIEC C host."""
    inputs,outputs=validate(c)
    out=out.resolve()
    mapping=None
    if "tags" in c or "bindings" in c:
        mapping=audit(c.get("tags"),out)
        ports=inputs+[y for y in outputs if y.startswith("Cmd_")]
        bind=c.get("bindings")
        check(isinstance(bind,dict) and set(bind)==set(ports),"bind each input and command port exactly once")
        check(len(set(bind.values()))==len(bind),"aliased port mapping")
        tagmap={t["name"]:t for t in c["tags"]}
        for port,name in bind.items():
            check(name in tagmap and tagmap[name]["kind"]==("DI" if port in inputs else "DO"),"invalid I/O binding for "+port)
        export_csv(out/"bindings.csv",["port","tag","active_high"],[
            dict(port=port,tag=bind[port],active_high=tagmap[bind[port]]["active_high"]) for port in ports])
    render(c,inputs,outputs,out)
    keys=["scenario","scan"]+inputs+outputs
    scenarios=set(); scans=0
    with (out/"stimulus.txt").open("w") as f:
        def prepared():
            nonlocal scans
            for name,j,iv,ev in vectors(c,inputs,outputs):
                scenarios.add(name); scans+=1
                print(int(j==0),*iv,file=f)
                yield dict(zip(keys,[name,j]+iv+ev,strict=True))
        export_csv(out/"expected.csv",keys,prepared())
    problems=(mapping["issue_count"]+mapping["unassigned_count"]+mapping["out_of_span_count"]) if mapping else 0
    result=dict(io_audit=mapping,io_issue_count=problems,io_status=("UNMAPPED" if mapping is None else
                "IO_REVIEW_REQUIRED" if problems else "IO_AUDIT_CLEAR"),logic_status="UNCOMPILED",status="UNCOMPILED",compiled=False,planned_scenarios=len(scenarios),
                planned_scans=scans,executed_scans=0,mismatch_count=None,verification_failures=1+problems,
                scope="Scheduled scan logic only. No vendor runtime, physical I/O, real-time or functional safety validation.")
    if c.get("compile")=="off": return dict(result,reason="generation only")
    cc=shutil.which("gcc") or shutil.which("clang")
    iec=shutil.which("iec2c")
    libs=[Path(os.environ["MATIEC_LIB"])] if os.getenv("MATIEC_LIB") else []
    if iec:
        prefix=Path(iec).resolve().parents[1]
        libs.extend([prefix/"lib",prefix.parent/"lib",prefix/"share/matiec",prefix/"lib/matiec"])
    lib=next((p.resolve() for p in libs if (p/"C/iec_std_lib.h").is_file() and (p/"ieclib.txt").is_file()),None)
    if not (cc and iec and lib):
        why="need iec2c, gcc or clang, and MATIEC_LIB with ieclib.txt and C/iec_std_lib.h"
        check(c.get("compile")!="required",why)
        return dict(result,reason=why)
    lines=execute(out,inputs,outputs,cc,iec,lib)
    check(len(lines)==scans,"missing or extra simulator output")
    examples=[]; mismatch_count=0; failed=set()
    def observed():
        nonlocal mismatch_count
        for (name,j,iv,ev),line in zip(vectors(c,inputs,outputs),lines,strict=True):
            actual=list(map(int,line.split()))
            check(len(actual)==len(outputs),"missing output field")
            for tag,a,b in zip(outputs,ev,actual,strict=True):
                if a!=b:
                    mismatch_count+=1; failed.add(name)
                    if len(examples)<30: examples.append(dict(scenario=name,scan=j,tag=tag,expected=a,actual=b))
            yield dict(zip(keys,[name,j]+iv+actual,strict=True))
    export_csv(out/"observed.csv",keys,observed())
    logic="HOST_MISMATCH" if failed else "HOST_MATCH"
    return dict(result,status="IO_REVIEW_REQUIRED" if problems else logic,logic_status=logic,
                compiled=True,executed_scans=scans,mismatch_count=mismatch_count,
                verification_failures=mismatch_count+problems,failed_scenarios=sorted(failed),
                mismatch_examples=examples,iec2c_sha256=sha(iec),compiler_sha256=sha(cc),
                runtime_headers_sha256={p.name:sha(p) for p in sorted((lib/"C").glob("*.h"))})

if __name__=="__main__": run(solve)
