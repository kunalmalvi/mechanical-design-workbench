"""Coupled lumped thermal network with piecewise constant heat inputs and exact segment transitions."""
import numpy as np
from scipy.linalg import expm
from caseio import run,fields,count,check,scalar

def solve(c,out,base):
    """Solve equilibrium and time history at named nodes with linear conductances, J/K and W."""
    fields(c,"nodes ambient_C capacitance_J_K ambient_W_K links phases","initial_C points_per_phase")
    names=c["nodes"]; n=count(len(names),1,60)
    check(len(set(names))==n and all(isinstance(k,str) and k.isidentifier() for k in names),"unique node names required")
    def vector(a):
        check(len(a)==n,"one value per node required")
        return np.array([scalar(v) for v in a],float)
    T0=scalar(c["ambient_C"]); C=vector(c["capacitance_J_K"]); h=vector(c["ambient_W_K"])
    check(np.all(C>0) and np.all(h>=0),"invalid capacity or ambient conductance")
    H=np.diag(h)
    for i,j,k in c["links"]:
        check(i!=j,"self link")
        idx=names.index(i); jdx=names.index(j); value=scalar(k,0)
        H[idx,idx]+=value; H[jdx,jdx]+=value; H[idx,jdx]-=value; H[jdx,idx]-=value
    check(np.linalg.eigvalsh(H).min()>0 and np.linalg.cond(H)<1e12,"thermal network disconnected from ambient or ill-conditioned")
    A=H/C[:,None]
    m=count(c.get("points_per_phase",100),2,5000)
    check(0<len(c["phases"])<=1000 and m*n*len(c["phases"])<=3000000,"empty or oversized cycle")
    t=0.; heat=np.zeros(n); steps=[]; a=np.eye(n); b=np.zeros(n)
    for p in c["phases"]:
        fields(p,"duration_s heat_W")
        dt=scalar(p["duration_s"],0); q=vector(p["heat_W"])
        steady=np.linalg.solve(H,q)
        transition=expm(-A*dt)
        a=transition@a
        b=steady+transition@(b-steady)
        steps.append((dt,steady,expm(-A*(dt/m))))
        t+=dt; heat+=q*dt
    mean_equilibrium=np.linalg.solve(H,heat/t)+T0
    periodic="initial_C" not in c
    if periodic:
        check(np.linalg.cond(np.eye(n)-a)<1e12,"periodic solve ill-conditioned")
        initial=np.linalg.solve(np.eye(n)-a,b)
    else: initial=vector(c["initial_C"])-T0
    y=initial.copy(); ts=0.; records=[[0.,*(y+T0)]]
    for dt,z,E in steps:
        for _ in range(m):
            y=z+E@(y-z); ts+=dt/m; records.append([ts,*(y+T0)])
    data=np.array(records)
    check(np.isfinite(data).all(),"non-finite temperatures")
    if periodic: check(np.allclose(y,initial,atol=1e-7,rtol=1e-7),"periodic closure failed")
    np.savetxt(out/"temperatures.csv",data,delimiter=",",comments="",header="time_s,"+",".join(k+"_C" for k in names))
    return dict(nodes=names,cycle_s=t,periodic=periodic,mean_power_W=heat.sum()/t,
                equilibrium_at_mean_load_C=mean_equilibrium,initial_C=initial+T0,final_C=y+T0,
                sampled_peak_C=data[:,1:].max(axis=0),cycle_storage_change_J=C@(y-initial),
                scope="Lumped constant conductance model. Check temperatures, loss assumptions, local hot spots and sampling independently.")

if __name__=="__main__": run(solve)
