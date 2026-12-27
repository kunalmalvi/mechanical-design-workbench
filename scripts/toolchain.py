"""Discover the requested open-source tools without treating detection as a successful engineering run."""
import ctypes.util, importlib.metadata, importlib.util, shutil, os, sys
from caseio import check,fields,run

def solve(c,out,base):
    """Use {} in the same Python and shell environment as the planned engineering work."""
    fields(c,"")
    tools={}
    for name,options in {
        "Blender":["blender"],"FreeCAD":["freecadcmd","FreeCADCmd"],"KiCad":["kicad-cli"],"ngspice":["ngspice"],
        "Gmsh":["gmsh"],"CalculiX":["ccx"],"blockMesh":["blockMesh"],"snappyHexMesh":["snappyHexMesh"],
        "checkMesh":["checkMesh"],"chtMultiRegionFoam":["chtMultiRegionFoam"],"foamMultiRun":["foamMultiRun"],
        "foamRun":["foamRun"],"PlatformIO":["pio","platformio"],"Renode":["renode"],"Renode tests":["renode-test"],
        "MatIEC":["iec2c"],"Host C compiler":["gcc","clang"],
        "Code_Aster":["run_aster","as_run"],"Elmer":["ElmerSolver"],"OpenModelica":["omc"],
        "SU2":["SU2_CFD"],"LinuxCNC":["linuxcnc"],"LinuxCNC interpreter":["rs274"],"ROS2":["ros2"],"Gazebo":["gz","ign"],
        "FFmpeg":["ffmpeg"],"FFprobe":["ffprobe"]
    }.items():
        tools[name]=next((shutil.which(x) for x in options if shutil.which(x)),None)
    gmsh_lib=ctypes.util.find_library("gmsh")
    packages={}
    for k in ["cadquery","skidl","numpy","scipy","pymupdf","ezdxf","reportlab","gmsh","platformio","pychrono","mujoco","skimage","simpy","openmdao","SALib","pyvista","rainflow","pint"]:
        if importlib.util.find_spec(k) is None: packages[k]=None
        else:
            try: packages[k]=importlib.metadata.version(k)
            except importlib.metadata.PackageNotFoundError: packages[k]="module detected"
    return dict(interpreter=sys.executable,executables=tools,packages=packages,gmsh_library=gmsh_lib,
                gmsh_backend_detected=bool(tools["Gmsh"] or gmsh_lib or packages["gmsh"]),
                matiec_lib=os.environ.get("MATIEC_LIB"),
                foam_version=os.environ.get("WM_PROJECT_VERSION"),
                missing_executables=[k for k,v in tools.items() if not v],
                scope="Discovery only. Confirm version, compatible backends, models, license, target and real output before reporting execution.")

if __name__=="__main__": run(solve)
