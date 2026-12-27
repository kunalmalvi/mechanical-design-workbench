"""Build or audit assemblies of CadQuery shapes in mm. Store one valid solid per occurrence."""
import csv, math, re, itertools
from pathlib import Path
import cadquery as cq
from caseio import run,check,fields,sha,dump

def inspect_step(src):
    check(src.suffix.lower() in (".stp",".step"),"STEP expected")
    solids=cq.importers.importStep(str(src)).solids().vals()
    check(solids and all(s.isValid() and s.Volume()>0 for s in solids),"invalid or empty solid(s)")
    return solids

def metrics(s):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    b=Bnd_Box()
    BRepBndLib.AddOptimal_s(s.wrapped,b,False,False)
    limits=b.Get()
    return dict(volume_mm3=s.Volume(),center_mm=list(s.Center().toTuple()),
                bounds_mm=[limits[:3],limits[3:]])

def clashes(parts):
    boxes={k:s.BoundingBox() for k,s in parts.items()}
    hits=[]
    for a,b in itertools.combinations(parts,2):
        p,q=boxes[a],boxes[b]
        if any(min(getattr(p,k+"max"),getattr(q,k+"max"))-
               max(getattr(p,k+"min"),getattr(q,k+"min"))<=1e-7 for k in "xyz"): continue
        overlap=parts[a].intersect(parts[b])
        v=sum(s.Volume() for s in overlap.Solids())
        if v>1e-6: hits.append(dict(pair=[a,b],volume_mm3=v))
    return hits

def verify(src,parts):
    shapes=inspect_step(src)
    vols=sorted(s.Volume() for s in shapes)
    target=sorted(s.Volume() for s in parts.values())
    check(len(vols)==len(target) and all(math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-5)
          for a,b in zip(vols,target)),"STEP round trip changed solid count or volumes")
    return shapes

def export(parts,out,colors=None,material=None,stl=False):
    """parts = {unique_name: positioned cq.Shape}. Colors are normalized RGB triples."""
    out=Path(out)
    folder=out/"parts";folder.mkdir()
    asm=cq.Assembly(name="Assembly")
    with (out/"bom.csv").open("w",newline="") as fp:
        w=csv.writer(fp); w.writerow(["occurrence","qty","material","volume_mm3","step"])
        for k,s in parts.items():
            check(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",k) and s.isValid() and
                  len(s.Solids())==1 and s.Volume()>0,"invalid solid or part name "+k)
            asm.add(s,name=k,color=cq.Color(*(colors or {}).get(k,(.54,.64,.71))))
            f=folder/(k+".step")
            check(s.exportStep(str(f)) is not None and f.exists(),"STEP export failed")
            verify(f,{k:s})
            if stl:
                check(s.exportStl(str(f.with_suffix(".stl")),tolerance=.02,angularTolerance=.12,relative=False),
                      "STL export failed")
            w.writerow([k,1,(material or {}).get(k,"UNSPECIFIED"),round(s.Volume(),5),str(f.relative_to(out))])
    path=out/"assembly.step"
    asm.export(str(path))
    shapes=verify(path,parts)
    cq.exporters.export(asm.toCompound(),str(out/"projection.svg"),opt={"showHidden":False,
                "projectionDir":(0.45,-1,1.65),"width":1000,"height":550,"showAxes":False})
    return dict(solids=len(shapes),round_trip_volume_mm3=sum(s.Volume() for s in shapes),
                interference_mm3=clashes(parts),parts={k:metrics(s) for k,s in parts.items()})

def solve(c,out,base):
    """Audit a supplied STEP, returning indexed solids in import order and any positive-volume overlaps."""
    fields(c,"step")
    src=base/c["step"]
    parts={f"solid_{i+1}":s for i,s in enumerate(inspect_step(src))}
    return dict(source_sha256=sha(src),parts={k:metrics(s) for k,s in parts.items()},
                overlaps=clashes(parts),scope="solid geometry only, input names and PMI not recovered")

if __name__=="__main__": run(solve)
