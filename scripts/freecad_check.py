"""Cross-read STEP in FreeCADCmd, save and reopen an FCStd document with one static feature per solid."""
import json,os,subprocess,shutil
from caseio import run,load,sha,fields,check

MACRO='''
import Part, FreeCAD as App, os, json
shape=Part.read(os.environ["MECH_STEP"])
assert shape.isValid() and len(shape.Solids)>0, "invalid STEP"
doc=App.newDocument("Imported")
for i,s in enumerate(shape.Solids):
    f=doc.addObject("Part::Feature","Solid%04i"%(i+1))
    f.Shape=s
doc.recompute()
doc.saveAs(os.environ["MECH_FCSTD"])
App.closeDocument(doc.Name)
loaded=App.openDocument(os.environ["MECH_FCSTD"])
items=[]
for obj in loaded.Objects:
    s=obj.Shape
    items.append(dict(name=obj.Name,valid=s.isValid(),volume_mm3=s.Volume,center_mm=list(s.CenterOfMass)))
assert len(items)==len(shape.Solids)
Part.makeCompound([obj.Shape for obj in loaded.Objects]).exportStep(os.environ["MECH_RETURN"])
with open(os.environ["MECH_INDEX"],"w") as fp:
    json.dump(dict(version=App.Version()[:3],items=items),fp)
App.closeDocument(loaded.Name)
'''

def solve(c,out,base):
    """Cross-check positive solid count and volumes using a separate FreeCAD process."""
    import numpy as np
    from cad import inspect_step,verify
    fields(c,"step")
    src=(base/c["step"]).resolve()
    shapes=inspect_step(src)
    exe=shutil.which("freecadcmd") or shutil.which("FreeCADCmd")
    check(exe,"FreeCADCmd unavailable")
    out=out.resolve()
    macro=out/"reimport.py"; macro.write_text(MACRO,encoding="utf8")
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME")}
    env.update(MECH_RETURN=str(out/"reopened.step"),MECH_STEP=str(src),MECH_FCSTD=str(out/"solids.FCStd"),MECH_INDEX=str(out/"index.json"))
    with (out/"freecad.log").open("w") as f:
        subprocess.run([exe,str(macro)],cwd=out,env=env,timeout=300,check=True,stdin=subprocess.DEVNULL,
                       stdout=f,stderr=subprocess.STDOUT)
    check((out/"index.json").is_file(),"no FreeCAD report, inspect freecad.log")
    result=load(out/"index.json")
    items=result["items"]
    check(len(items)==len(shapes) and all(i["valid"] and i["volume_mm3"]>0 for i in items),"invalid solids")
    verify(out/"reopened.step",dict(enumerate(shapes)))
    vols=np.array(sorted(s.Volume() for s in shapes))
    delta=abs(vols-np.array(sorted(i["volume_mm3"] for i in items)))
    check(np.allclose(delta,0,atol=1e-5+1e-6*vols),"volume mismatch")
    return dict(source_sha256=sha(src),solids=len(shapes),freecad_version=result["version"],
                aggregate_volume_mm3=vols.sum(),max_volume_difference_mm3=delta.max(),
                scope="Static imported solids. CAD history, mates, PMI, colors and assembly hierarchy are not preserved.")

if __name__=="__main__": run(solve)
