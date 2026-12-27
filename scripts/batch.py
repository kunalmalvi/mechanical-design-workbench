"""Run a reviewed, standalone ngspice netlist or CalculiX deck in a new job directory."""
from pathlib import Path
import re,subprocess,shutil,math,os
from caseio import check,run,fields,sha,count

def solve(c,out,base):
    """Use only for inspected, self-contained models without external commands, dynamic modules or includes."""
    fields(c,"file","timeout_s")
    src=(base/c["file"]).resolve()
    ccx=src.suffix.lower()==".inp"
    check(ccx or src.suffix.lower() in (".cir",".sp",".spice"),"use .inp or SPICE netlist")
    raw=src.read_text(encoding="utf-8-sig")
    check(raw.strip(),"empty source")
    timeout=count(c.get("timeout_s",240),1,3600)
    if ccx:
        check(not re.search(r"(?im)^\s*\*include\b|\binput\s*=",raw),"resolve and review all external files separately")
        shutil.copyfile(src,out/"job.inp")
        args=["ccx","-i","job"]
    else:
        check(not re.search(r"(?im)^\s*\.(?:control|inc\w*|lib|shell|osdi|pre_osdi|hdl|load\w*)\b",raw),
              "batch mode accepts standalone circuits, no control script or external models")
        shutil.copyfile(src,out/"job.cir")
        args=["ngspice","-n","-b","-o","spice.log","job.cir"]
    exe=shutil.which(args[0]); check(exe,args[0]+" unavailable")
    env=dict(os.environ,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    with (out/"console.log").open("w") as f:
        proc=subprocess.run([exe]+args[1:],cwd=out,env=env,timeout=timeout,stdout=f,
                            stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    check(proc.returncode==0,"nonzero solver exit, inspect logs")
    log=(out/("console.log" if ccx else "spice.log")).read_text(errors="replace")
    warnings=[s.strip() for s in log.splitlines() if "warning" in s.lower()]
    check(not re.search(r"(?im)^\s*(?:\*+)?(?:fatal|error)\b|simulation interrupted|timestep too small|singular matrix|measure.*failed|simulation\(s\) aborted",log),"solver diagnostics need review")
    answer=dict(solver=Path(exe).name,source_sha256=sha(src),warning_lines=warnings,
                warning_count=len(warnings),scope="Execution evidence only. Inspect log, diagnostics, field content, units and engineering limits.")
    if ccx:
        frd=out/"job.frd"
        check("Job finished" in log and frd.is_file() and frd.stat().st_size>0,"no completed CalculiX field output")
        maxima={}; field=None
        # ASCII FRD field records, full-precision calculations should use the original solver fields.
        with frd.open(errors="replace") as fp:
            for s in fp:
                if s.startswith(" -4"):
                    field=s.split()[1]
                elif s.startswith(" -3"):
                    field=None
                elif s.startswith(" -1") and field in ("DISP","STRESS"):
                    a=[float(s[k:k+12]) for k in range(13,len(s.rstrip()),12) if s[k:k+12].strip()]
                    check(all(math.isfinite(v) for v in a),"non-finite FRD data")
                    if field=="DISP":
                        value=math.sqrt(sum(v*v for v in a[:3]))
                    else:
                        x,y,z,xy,yz,zx=a[:6]
                        value=math.sqrt(.5*((x-y)**2+(x-z)**2+(y-z)**2)+3*(xy**2+yz**2+zx**2))
                    maxima[field]=max(maxima.get(field,0),value)
        check(maxima,"no supported displacement or stress records in ASCII FRD")
        answer.update(max_displacement_model_units=maxima.get("DISP"),max_nodal_vm_model_units=maxima.get("STRESS"),
                      interpretation="Maxima across all parsed increments. Nodal stresses differ from integration point values.")
    else:
        nums=re.findall(r"(?im)^\s*([a-z_]\w*)\s*=\s*([-+0-9.eE]+)(?:\s|$)",log)
        expected=set(x.lower() for x in re.findall(r"(?im)^\s*\.meas(?:ure)?\s+\w+\s+(\w+)",raw))
        values={k.lower():float(v) for k,v in nums if k.lower() in expected}
        check(values and set(values)==expected and all(math.isfinite(v) for v in values.values()),
              "require complete finite .measure results, inspect spice.log")
        answer["measurements"]=values
    return answer

if __name__=="__main__": run(solve)
