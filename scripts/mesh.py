"""Isolate Gmsh's OCC runtime from CadQuery. Accept STEP data only."""
import ctypes as C, ctypes.util, os, sys, shutil, subprocess
from pathlib import Path
from caseio import scalar,check

def mesh(src, dst, h):
    check(src.suffix.lower() in (".stp",".step") and src.is_file(),"require STEP file")
    check(dst.suffix == ".msh" and not dst.exists(),"require fresh .msh path")
    h=scalar(h,0)
    exe=shutil.which("gmsh")
    if exe:
        subprocess.run([exe,str(src.resolve()),"-3","-order","1","-format","msh2","-clmin",str(h),
                        "-clmax",str(h),"-o",str(dst.resolve())],check=True)
        return
    name=ctypes.util.find_library("gmsh")
    if not name:
        import gmsh
        gmsh.initialize([],readConfigFiles=False)
        try:
            gmsh.open(str(src))
            for k,v in options(h).items(): gmsh.option.setNumber(k,v)
            gmsh.model.mesh.generate(3)
            gmsh.write(str(dst))
        finally: gmsh.finalize()
        return
    print("Gmsh library",name,flush=True)
    api=C.CDLL(name)
    def call(op,*args):
        err=C.c_int()
        func=getattr(api,"gmsh"+op)
        func.restype=None
        func(*args,C.byref(err))
        if err.value: raise RuntimeError(f"{op} error {err.value}")
    call("Initialize",0,None,0,0)
    try:
        call("Open",os.fsencode(src.resolve()))
        for k,v in options(h).items(): call("OptionSetNumber",k.encode(),C.c_double(v))
        call("ModelMeshGenerate",3)
        call("Write",os.fsencode(dst.resolve()))
    finally: call("Finalize")

def options(h):
    return {"Mesh.MeshSizeMin":h,"Mesh.MeshSizeMax":h,"Mesh.ElementOrder":1,
            "Mesh.Binary":0,"Mesh.MshFileVersion":2.2,"Mesh.SaveAll":1,"General.NumThreads":1}

if __name__=="__main__":
    mesh(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]))
