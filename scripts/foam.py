"""Run a local, reviewed OpenFOAM case with recorded fresh inputs and explicit result expectations."""
import re,shutil,subprocess,math
from pathlib import Path
from caseio import check,count,fields,sha,run

def solve(c,out,base):
    """Run serial OpenFOAM in a fresh copy. Only use reviewed dictionaries, libraries and code."""
    fields(c,"case_dir solver final_time fields","block_mesh snappy regions timeout_s")
    src=(base/c["case_dir"]).resolve()
    check(src.is_dir() and not out.resolve().is_relative_to(src),"keep output outside source case")
    check(all((src/f).is_file() for f in ["system/controlDict","system/fvSchemes","system/fvSolution"])
          or ((src/"system/controlDict").is_file() and c.get("regions")),"missing case dictionaries")
    solver=c["solver"]
    check(solver in ("icoFoam","simpleFoam","pimpleFoam","buoyantSimpleFoam","chtMultiRegionFoam",
                     "foamRun","foamMultiRun","laplacianFoam","interFoam","cavitatingFoam","compressibleInterFoam","buoyantPimpleFoam","chtMultiRegionSimpleFoam","multiphaseInterFoam"),"unsupported OpenFOAM solver")
    reg=c.get("regions",[])
    check(isinstance(reg,list) and all(re.fullmatch(r"[A-Za-z0-9_-]+",r) for r in reg),"invalid regions")
    check(isinstance(c["fields"],list) and c["fields"],"list final fields relative to time folder")
    check(all(type(c.get(k,False)) is bool for k in ("block_mesh","snappy")),"invalid flags")
    final=str(c["final_time"])
    check(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?",final) and float(final)>0,"invalid final time")
    timeout=count(c.get("timeout_s",300),1,7200)
    folder=(out/"case").resolve()
    sources={}
    for p in src.rglob("*"):
        check(not p.is_symlink(),"use self-contained inputs without links")
        if p.is_file(): sources[str(p.relative_to(src))]=sha(p)
    check(not (src/final).exists(),"start from clean inputs, remove old times from a working copy")
    shutil.copytree(src,folder)
    def job(name,args,tag):
        binary=shutil.which(name)
        check(binary,"missing "+name+" in active OpenFOAM environment")
        path=out/(tag+".log")
        with path.open("w") as f:
            r=subprocess.run([binary,*args],cwd=folder,timeout=timeout,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
        log=path.read_text(errors="replace")
        check(r.returncode==0 and not re.search(r"FOAM FATAL|floating point exception(?! trapping)|\b(?:nan|inf)\b",log,re.I),
              "inspect "+path.name)
        return log
    check(not (reg and c.get("snappy")),"generate and split multiregion mesh before this run")
    if c.get("block_mesh"): job("blockMesh",[],"blockMesh")
    if c.get("snappy"): job("snappyHexMesh",["-overwrite"],"snappyHexMesh")
    for r in (reg or [""]):
        log=job("checkMesh",["-region",r] if r else [],"checkMesh"+r)
        check("Mesh OK" in log,"mesh check incomplete, inspect log")
    log=job(solver,[],"solver")
    check(re.search(r"(?m)^End\s*$",log),"solver completion marker missing")
    for name in c["fields"]:
        p=(folder/final/name).resolve()
        check(p.is_relative_to(folder/final) and p.is_file() and p.stat().st_size>0,"missing "+name)
    vals=re.findall(r"(?m)^Time = ([-+eE.0-9]+)",log)
    check(vals and math.isclose(float(vals[-1]),float(final),rel_tol=1e-8),"last time differs from requested output")
    residuals={}
    for field,r in re.findall(r"Solving for ([\w.]+), Initial residual = [^,]+, Final residual = ([\d.eE+-]+)",log):
        residuals[field]=float(r)
    return dict(solver=solver,final_time=final,steps=len(vals),final_fields=c["fields"],
                last_linear_residuals=residuals,inputs_sha256=sources,
                scope="Solver exit and expected field presence only. Verify mesh, convergence, balance, time resolution and physical assumptions independently.")

if __name__=="__main__": run(solve)
