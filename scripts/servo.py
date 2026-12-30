"""Sampled position control of a single mechanical axis with a zero-order hold and actuator limits."""
import numpy as np
from scipy.signal import cont2discrete
from caseio import check,fields,scalar,count,run

def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    """Simulate a position step and optional load disturbance. Offline calculations only."""
    fields(c,"mass_kg drag_Ns_m stiffness_N_m kp_N_m kd_Ns_m ki_N_ms force_limit_N dt_s duration_s step_m band_m",
             "disturbance_N disturbance_s")
    m=scalar(c["mass_kg"],0); dt=scalar(c["dt_s"],0); end=scalar(c["duration_s"],0)
    n=count(round(end/dt),3,250000)
    check(abs(n*dt-end)<1e-8*end,"duration must be an integer number of steps")
    b,k,kp,kd,ki=[scalar(c[t]) for t in "drag_Ns_m stiffness_N_m kp_N_m kd_Ns_m ki_N_ms".split()]
    check(min(b,k,kd,ki)>=0 and kp>0,"invalid plant or controller")
    limit=scalar(c["force_limit_N"],0); target=scalar(c["step_m"])
    check(target!=0,"zero step")
    band=scalar(c["band_m"],0,abs(target))
    load=scalar(c.get("disturbance_N",0))
    tload=scalar(c.get("disturbance_s",0))
    check(0<=tload<end,"disturbance outside run")
    A,B,_,_,_=cont2discrete((np.array([[0.,1.],[-k/m,-b/m]]),np.array([[0.],[1/m]]),
                               np.eye(2),np.zeros((2,1))),dt)
    feedback=np.array([kp,kd])
    closed=A-B@feedback[None,:]
    if ki: closed=np.block([[closed,B], [np.array([[-ki*dt,0]]),np.ones((1,1))]])
    poles=np.linalg.eigvals(closed)
    # Return ratio under negative feedback. Resolve all sampled gain/phase crossings.
    omega=np.geomspace(1e-8,np.pi,24001)
    z=np.exp(1j*omega)
    G=np.linalg.solve(z[:,None,None]*np.eye(2)-A,np.broadcast_to(B,(len(z),2,1)))[:,:,0]
    L=G[:,0]*(kp+ki*dt/(z-1))+G[:,1]*kd
    gain=20*np.log10(np.maximum(abs(L),1e-30)); phase=np.degrees(np.unwrap(np.angle(L)))
    if phase[0]>90: phase-=360
    margins=[]
    for j in np.flatnonzero(np.diff(np.signbit(gain))):
        f=gain[j]/(gain[j]-gain[j+1])
        ph=phase[j]+f*(phase[j+1]-phase[j])
        margins.append(dict(frequency_Hz=(omega[j]+f*(omega[j+1]-omega[j]))/(2*np.pi*dt),phase_margin_deg=180+ph))
    gm=[]
    for j in np.flatnonzero(np.diff(np.signbit(L.imag))):
        f=L[j].imag/(L[j].imag-L[j+1].imag)
        real=L[j].real+f*(L[j+1].real-L[j].real)
        if real<0: gm.append(-20*np.log10(-real))
    if L[-1].real<0 and abs(L[-1].imag)<1e-9: gm.append(-20*np.log10(-L[-1].real))
    evidence.numeric("frequency.csv","frequency_Hz,loop_dB,phase_deg",np.c_[omega/(2*np.pi*dt),gain,phase])
    x=np.zeros(2); integ=0.; sol=[]
    for j in range(n+1):
        t=j*dt; e=target-x[0]
        demand=kp*e-kd*x[1]+integ
        applied=min(limit,max(-limit,demand))
        extra=load if t>=tload else 0.
        sol.append([t,*x,e,demand,applied,extra])
        if (demand-applied)*e<=0: integ+=ki*dt*e
        x=A@x+B[:,0]*(applied+extra)
    y=np.array(sol)
    check(np.isfinite(y).all(),"non-finite response")
    evidence.numeric("response.csv","time_s,x_m,v_m_s,error_m,demand_N,applied_N,load_N",y)
    outside=np.flatnonzero(abs(y[:,3])>band)
    return dict(spectral_radius=max(abs(poles)),linear_stable=bool(max(abs(poles))<1),
                gain_crossings=margins,gain_changes_to_crossing_dB=gm,
                gain_increase_margin_dB=min((v for v in gm if v>=0),default=None),
                gain_decrease_margin_dB=min((-v for v in gm if v<0),default=None),
                min_phase_margin_deg=min((v["phase_margin_deg"] for v in margins),default=None),
                overshoot_pct=100*max(0.,(y[:,1]/target).max()-1),
                settled_from_s=None if outside[-1]==n else y[outside[-1]+1,0],
                final_error_m=y[-1,3],peak_force_N=abs(y[:-1,5]).max(),
                saturated_fraction=np.mean(abs(y[:-1,4])>limit),
                scope="Rigid one-axis plant, velocity feedback, conditional integration, no extra delay. Margins estimated from sampled unsaturated loop. Null means unresolved. Check poles and time history.")

if __name__=="__main__": run(solve)
