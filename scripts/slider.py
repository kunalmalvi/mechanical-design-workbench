"""Parametric in-line slider-crank, constant angular speed. mm for geometry, SI for dynamics."""
import math,csv
import cadquery as cq
from cutcheck import inspect as inspect_cut
import numpy as np
from caseio import run,fields,scalar,count,check,dump
from cad import export,clashes

def cyl(d,z,h,x=0,y=0):
    return cq.Solid.makeCylinder(d/2,h,(x,y,z))

def box(x,y,z,w,d,h):
    return cq.Solid.makeBox(w,d,h,(x,y,z))

def parts_at_zero(r,L,clearance):
    # Frame and integral open-ended T guide. Shaft projects toward negative Z.
    left=-r-21; right=L+r+27; half=max(r+22,40)
    start=L-r-20; length=2*r+40
    frame=box(left,-half,-10,right-left,2*half,10).cut(cyl(16+clearance,-11,12))
    for x in [left+9,right-9]:
        for y in [-half+9,half-9]: frame=frame.cut(cyl(7,-11,12,x,y))
    gap=16+clearance/2
    for sign in [-1,1]:
        wall=box(start,gap if sign==1 else -23,0,length,23-gap,8.9)
        lip=box(start,12 if sign==1 else -gap,8.2,length,gap-12,.7)
        frame=frame.fuse(wall,lip)
    crank=cyl(2*r+22,0,8).fuse(cyl(16,-34,34)).cut(cyl(6,1.5,8,r))
    collar=cyl(25,-16.2,6).cut(cyl(16,-17,8))
    shoe=box(-16,-16,0,32,32,8).cut(cyl(6,1.5,8))
    pin=cyl(6,2,6).fuse(cyl(10,8,8),cyl(15,16,4))
    profile=cq.Workplane("XY",origin=(0,0,9)).center(L/2,0).slot2D(L+22,22).extrude(6)
    link=profile.val().cut(cyl(10+clearance,8,8),cyl(10+clearance,8,8,L))
    return {k:v.clean() for k,v in dict(Frame=frame,Crankshaft=crank,Collar=collar,
                Crosshead=shoe,CrankPin=pin,SlidePin=pin,Rod=link).items()}

def pose(raw,r,L,theta):
    x,y=r*math.cos(theta),r*math.sin(theta)
    dx=math.sqrt(L**2-y**2)
    def rotate(s,a): return s.rotate((0,0,0),(0,0,1),math.degrees(a))
    return dict(Frame=raw["Frame"],Collar=raw["Collar"],Crankshaft=rotate(raw["Crankshaft"],theta),
                CrankPin=raw["CrankPin"].translate((x,y,0)),
                Rod=rotate(raw["Rod"],math.atan2(-y,dx)).translate((x,y,0)),
                SlidePin=raw["SlidePin"].translate((x+dx,0,0)),
                Crosshead=raw["Crosshead"].translate((x+dx,0,0)))

def motion(r,L,rpm,mass,drag,path):
    t=np.linspace(0,2*np.pi,721)
    w=rpm*np.pi/30; a,b=r/1000,L/1000
    si,co=np.sin(t),np.cos(t); d=np.sqrt(b*b-a*a*si**2)
    x=a*co+d
    dx=-a*si-a*a*si*co/d
    ddx=-a*co-a*a*(co**2-si**2)/d-a**4*(si*co)**2/d**3
    v=w*dx; acc=w*w*ddx
    sign=np.where(np.abs(si)<1e-12,0,np.sign(v))
    effort=mass*acc+drag*sign
    torque=effort*dx
    err=np.abs(np.hypot(x-a*co,a*si)-b)
    check(err.max()<1e-10 and abs(np.ptp(x)-2*a)<1e-10,"kinematic closure failed")
    with path.open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow("time_s angle_deg crank_x_mm crank_y_mm slider_x_mm speed_m_s accel_m_s2 rod_axial_N_compression drive_Nm".split())
        writer.writerows(zip(t/w,np.degrees(t),r*co,r*si,1000*x,v,acc,effort*b/d,torque))
    return dict(stroke_mm=1000*np.ptp(x),peak_speed_m_s=abs(v).max(),peak_abs_accel_m_s2=abs(acc).max(),
                peak_abs_drive_Nm=abs(torque).max(),work_per_rev_J=np.trapezoid(torque,t),
                expected_drag_work_J=4*a*drag,max_closure_error_mm=1000*err.max(),
                model="rigid links, imposed rpm, lumped translating mass and bidirectional resisting force; no link inertia or friction beyond input drag")

def solve(c,out,base):
    """Generate CAD, interference samples, 1:1 flat profile, and one revolution of motion."""
    fields(c,"radius_mm rod_mm diametral_gap_mm rpm slider_kg drag_N","pose_deg checks stl")
    r=scalar(c["radius_mm"],16); L=scalar(c["rod_mm"],2*r+32)
    gap=scalar(c["diametral_gap_mm"],0,1)
    rpm=scalar(c["rpm"],0); m=scalar(c["slider_kg"],0); drag=scalar(c["drag_N"])
    check(drag>=0 and type(c.get("stl",False)) is bool,"invalid drag or stl")
    n=count(c.get("checks",12),4,720)
    raw=parts_at_zero(r,L,gap)
    colors=dict(Frame=(.37,.48,.57),Crankshaft=(.12,.29,.38),Collar=(.52,.64,.65),
                Crosshead=(.08,.53,.51),CrankPin=(.78,.81,.85),SlidePin=(.78,.81,.85),Rod=(.98,.58,.18))
    parts=pose(raw,r,L,math.radians(scalar(c.get("pose_deg",45))))
    result=export(parts,out,colors,stl=c.get("stl",False))
    link=raw["Rod"].translate((0,0,-9))
    link.exportStep(str(out/"rod_local.step"))
    cq.exporters.exportDXF(cq.Workplane("XY").newObject([link]).faces("<Z").wires(),
                          str(out/"rod.dxf"),doc_units=4)
    profile=inspect_cut(out/"rod.dxf","0",6,out/"rod_local.step")
    check(len(profile["contours"])==3 and all(
        row["diameter_mm"] and math.isclose(row["diameter_mm"],10+gap,abs_tol=1.e-6)
        for row in profile["contours"][1:]),"rod bore verification failed")
    result["rod_profile"]=profile
    samples=[]
    for angle in np.arange(n)*360/n:
        hits=clashes(pose(raw,r,L,math.radians(angle)))
        samples.append(dict(angle_deg=angle,hits=hits))
    dump(out/"interference.json",samples)
    result.update(poses_checked=n,poses_with_clashes=sum(bool(s["hits"]) for s in samples),
                  dynamics=motion(r,L,rpm,m,drag,out/"motion.csv"),
                  details="Nominal envelope. Smooth suppressed threads, collar attachment and drive interface unresolved. No lubrication, guards or production fits established. Sampled poses only.")
    return result

if __name__=="__main__": run(solve)
