"""In-line translating roller follower, external radial cam, 4-5-6-7 rise and return."""
import numpy as np
from caseio import run,fields,scalar,count,check

def solve(c,out,base):
    """Generate follower history, roller envelope, curvature and optional cam CAD."""
    req="base_radius_mm roller_radius_mm lift_mm rpm rise_deg return_deg moving_kg spring_N_mm preload_N high_dwell_deg pressure_limit_deg bore_mm thickness_mm"
    fields(c,req,"samples export_step")
    for k in req.split():
        if k!="high_dwell_deg": scalar(c[k],0)
    R=c["base_radius_mm"]; a=c["roller_radius_mm"]; lift=c["lift_mm"]
    check(c["bore_mm"]/2<R,"bore intersects base circle")
    beta,gamma,hold=np.radians([c["rise_deg"],c["return_deg"],scalar(c["high_dwell_deg"])])
    check(hold>=0 and beta+gamma+hold<=2*np.pi+1e-12,"phase windows exceed one turn")
    n=count(c.get("samples",720),120,7200)
    w=c["rpm"]*np.pi/30
    check(c["pressure_limit_deg"]<90 and type(c.get("export_step",True)) is bool,"invalid pressure limit or CAD flag")
    def evaluate(t):
        s=np.zeros((4,len(t)))
        s[0,(t>=beta)&(t<beta+hold)]=lift
        for start,width,sgn in ((0,beta,1),(beta+hold,gamma,-1)):
            sel=(t>=start)&(t<start+width)
            u=(t[sel]-start)/width
            poly=np.polynomial.Polynomial([0,0,0,0,35,-84,70,-20])
            for j in range(4):
                s[j,sel]=lift*sgn*poly.deriv(j)(u)/(width**j)
            if sgn==-1: s[0,sel]+=lift
        travel,dr,d2,d3=s
        r=R+a+travel; norm=np.hypot(r,dr)
        st,ct=np.sin(t),np.cos(t)
        px,py=r*st,r*ct
        x=px-a*(px-dr*ct)/norm; y=py-a*(py+dr*st)/norm
        kappa=(r*r+2*dr**2-r*d2)/norm**3
        angle=np.arctan2(dr,r)
        accel=d2*w*w*.001
        contact=(c["preload_N"]+c["spring_N_mm"]*travel+c["moving_kg"]*accel)/np.cos(angle)
        return np.stack([np.degrees(t),t/w,travel,dr*w*.001,accel,d3*w**3*.001,np.degrees(angle),kappa,
                         contact,px,py,x,y],axis=1)
    t=np.linspace(0,2*np.pi,n+1)
    z=evaluate(t)
    peaks=evaluate(np.unique(np.r_[np.linspace(0,2*np.pi,4*n+1),
              np.linspace(0,beta,501),np.linspace(beta+hold,beta+hold+gamma,501)]))
    check(np.allclose(z[0,2:],z[-1,2:],atol=1e-7),"closure failed")
    header="angle_deg,time_s,lift_mm,speed_m_s,accel_m_s2,jerk_m_s3,pressure_deg,curvature_per_mm,normal_N,pitch_x_mm,pitch_y_mm,cam_x_mm,cam_y_mm"
    np.savetxt(out/"cam.csv",z,delimiter=",",header=header,comments="")
    mid=evaluate((t[1:]+t[:-1])/2)[:,-2:]
    chord=np.linalg.norm(mid-(z[1:,-2:]+z[:-1,-2:])/2,axis=1)
    maxphi=abs(peaks[:,6]).max()
    rho=1/peaks[:,7].max()
    normal=peaks[:,8].min()
    defects=[]
    if rho<=a: defects.append("local undercut")
    if normal<=0: defects.append("contact loss")
    if maxphi>c["pressure_limit_deg"]: defects.append("pressure angle")
    if min(beta,gamma)*n/(2*np.pi)<24: defects.append("insufficient motion samples")
    result=dict(peak_pressure_deg=maxphi,pressure_margin_deg=c["pressure_limit_deg"]-maxphi,
                minimum_convex_pitch_radius_mm=rho,undercut_margin_mm=rho-a,
                minimum_normal_N=normal,peak_abs_accel_m_s2=abs(peaks[:,4]).max(),
                peak_abs_jerk_m_s3=abs(peaks[:,5]).max(),max_mid_chord_error_mm=chord.max(),
                issues=defects,issue_count=len(defects),step_exported=False,
                scope="Sampled ideal horizontal follower. No tool force, friction, deflection, contact stress or surge. Recheck interpolation and cutter envelope before CAM.")
    if not defects:
        import ezdxf
        pts=z[:-1,-2:].tolist()
        doc=ezdxf.new("R2010",units=4); ms=doc.modelspace()
        ms.add_lwpolyline(pts,close=True)
        ms.add_circle((0,0),c["bore_mm"]/2)
        doc.saveas(out/"cam.dxf")
        re=ezdxf.readfile(out/"cam.dxf")
        check(not re.audit().has_errors and re.modelspace().query("LWPOLYLINE")[0].closed,"DXF check failed")
        if c.get("export_step",True):
            import cadquery as cq
            from cad import export
            # Preserve the exact sampled DXF polygon, with no unverified spline overshoot.
            p=cq.Workplane("XY").polyline([tuple(x) for x in pts]).close().extrude(c["thickness_mm"])
            cam=p.faces(">Z").workplane(origin=(0,0,c["thickness_mm"])).hole(c["bore_mm"]).val()
            result.update(export({"Cam":cam},out),step_exported=True)
    return result

if __name__=="__main__": run(solve)
