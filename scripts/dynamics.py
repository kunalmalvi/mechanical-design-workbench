"""Transient machine dynamics with coupled masses, damping, stiffness and cubic springs."""
import numpy as np
from scipy.linalg import eigh,cho_factor,cho_solve
from scipy.integrate import solve_ivp
from caseio import run,fields,scalar,count,check

def integrate(rhs,state,end,n,max_step,rtol=1e-8,method="DOP853"):
    """For custom models supply a trusted Python derivative function, in consistent units."""
    t=np.linspace(0,end,n)
    sol=solve_ivp(rhs,(0,end),state,t_eval=t,max_step=max_step,method=method,
                  rtol=rtol,atol=rtol*1e-4)
    check(sol.success and len(sol.t)==n and np.isfinite(sol.y).all(),sol.message)
    return t,sol.y.T

def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    """Integrate M x'' + C x' + K x + k3 x^3 = F(t). SI translational coordinates."""
    fields(c,"M_kg C_Ns_m K_N_m x0_m v0_m_s forces_s_N samples","cubic_N_m3 max_step_s rtol method")
    n=count(len(c["x0_m"]),1,100)
    def arr(data,shape):
        raw=np.asarray(data,dtype=object)
        check(raw.shape==shape and all(type(v) in (int,float) for v in raw.flat),"expected numeric matrix or vector")
        a=np.array(data,dtype=float)
        check(a.shape==shape and np.isfinite(a).all(),"bad matrix or vector")
        return a
    M,C,K=[arr(c[k],(n,n)) for k in ("M_kg","C_Ns_m","K_N_m")]
    for a in (M,C,K):
        check(np.allclose(a,a.T,atol=1e-12,rtol=1e-12) and np.linalg.eigvalsh(a).min()>=-1e-12,
              "matrices must be symmetric positive semidefinite")
    chol=cho_factor(M)
    k3=arr(c.get("cubic_N_m3",[0]*n),(n,))
    check(np.all(k3>=0),"nonnegative cubic stiffness required")
    X=arr(c["x0_m"],(n,)); V=arr(c["v0_m_s"],(n,))
    f=arr(c["forces_s_N"],(len(c["forces_s_N"]),n+1))
    check(len(f)>=2 and f[0,0]==0 and np.all(np.diff(f[:,0])>0),"use increasing force times starting at zero")
    omega=np.sqrt(np.maximum(eigh(K,M,eigvals_only=True),0))
    end=f[-1,0]; N=count(c["samples"],3,500000)
    check(n*N<=5000000,"too many output values")
    step=min(np.diff(f[:,0]).min()/4, end/(N-1),2*np.pi/(32*max(omega[-1],1e-16)))
    if "max_step_s" in c: step=min(step,scalar(c["max_step_s"],0))
    check(end/step<=500000,"shorten interval or use a specialized stiff model")
    method=c.get("method","DOP853")
    check(method in ("DOP853","Radau","RK45"),"unsupported method")
    def rhs(t,y):
        x,v=y[:n],y[n:2*n]
        p=np.array([np.interp(t,f[:,0],col) for col in f[:,1:].T])
        acceleration=cho_solve(chol,p-C@v-K@x-k3*x**3)
        return np.r_[v,acceleration,p@v,v@C@v]
    rtol=scalar(c.get("rtol",1.e-8),1e-13,1e-3)
    t,y=integrate(rhs,np.r_[X,V,0.,0.],end,N,step,rtol,method)
    x,v=y[:,:n],y[:,n:2*n]
    energy=.5*np.sum((v@M)*v+(x@K)*x,axis=1)+.25*(x**4)@k3
    err=energy-energy[0]-y[:,-2]+y[:,-1]
    labels=["time_s"]+[f"{k}{j+1}_{u}" for k,u in (("x","m"),("v","m_s")) for j in range(n)]
    header=",".join(labels+["work_J","dissipation_J","energy_J","balance_error_J"])
    evidence.numeric("response.csv",header,np.c_[t,y,energy,err])
    return dict(linear_natural_Hz=omega/(2*np.pi),max_abs_x_m=np.abs(x).max(0),max_abs_v_m_s=np.abs(v).max(0),
                max_abs_energy_balance_J=np.abs(err).max(),max_step_s=step,method=method,
                linear_samples_per_fastest_cycle=None if omega[-1]==0 else 2*np.pi*(N-1)/(end*omega[-1]),
                interpretation="Undamped linear frequencies. Extrema are sampled. Check resolution at nonlinear and forcing frequencies.")

if __name__=="__main__": run(solve)
