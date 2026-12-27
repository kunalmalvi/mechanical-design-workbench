"""Normal modes on constrained homogeneous STEP solids with consistent T10 mass."""
from math import prod,factorial
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import eigsh
from solid import assemble,apply,mesh_part,EDGES
from caseio import run,fields,check,scalar,count,sha

def reference_mass():
    # Integrate Ni Nj exactly using moments of barycentric coordinates.
    basis=[[(2,[i,i]),(-1,[i])] for i in range(4)]+[[(4,list(e))] for e in EDGES]
    def integral(m):
        return 6*prod(factorial(m.count(j)) for j in range(4))/factorial(3+len(m))
    M=np.array([[sum(a*b*integral(j+k) for a,j in p for b,k in q) for p in basis] for q in basis])
    check(abs(M.sum()-1)<1e-12 and np.linalg.eigvalsh(M).min()>0,"reference mass inconsistency")
    return M

def solve(c,out,base):
    """Return natural frequencies and mass-normalized displacement modes. N, mm, s, density in kg/m3."""
    fields(c,"step h_mm E_MPa nu density_kg_m3 supports modes")
    rho=scalar(c["density_kg_m3"],0)
    src,x,t,faces,ids=mesh_part(c,out,base)
    fixed,_=apply(x,faces,ids,dict(c,loads=[]),out,modal=True)
    K,v,_,_,_,_=assemble(x,t,scalar(c["E_MPa"],0),scalar(c["nu"],-1,.499))
    # In N/mm stiffness units the inertial unit is 1000 kg.
    entries=(v[:,None,None]*reference_mass()*(rho*1.e-12)).ravel()
    m=sparse.coo_matrix((entries,(np.repeat(t,10,axis=1).ravel(),np.tile(t,(1,10)).ravel())),
                        shape=(len(x),len(x))).tocsr()
    check(np.isclose(m.sum()*1000,v.sum()*rho*1e-9,atol=1e-14,rtol=1e-10),"mass mismatch")
    free=~fixed.ravel()
    K=K[free][:,free].tocsc()
    M=sparse.kron(m,sparse.eye(3),format="csr")[free][:,free].tocsc()
    k=count(c["modes"],1,min(30,K.shape[0]-1))
    ev,Y=eigsh(K,k=k,M=M,sigma=0.0,which="LM",tol=1e-10,v0=np.random.default_rng(72).standard_normal(K.shape[0]))
    order=np.argsort(ev); ev=ev[order]; Y=Y[:,order]
    residual=np.linalg.norm(K@Y-(M@Y)*ev,axis=0)/np.linalg.norm(K@Y,axis=0)
    orth=np.max(np.abs(Y.T@(M@Y)-np.eye(k)))
    check(ev.min()>0 and residual.max()<1e-5 and orth<1e-6,"rigid, singular, or inaccurate modes")
    freq=np.sqrt(ev)/(2*np.pi)
    modes=np.zeros((x.size,k)); modes[free]=Y
    np.savez_compressed(out/"modes.npz",x_mm=x,tet10=t,frequency_Hz=freq,
                        modes=modes.T.reshape(k,len(x),3),fixed=fixed)
    return dict(source_sha256=sha(src),nodes=len(x),elements=len(t),mass_kg=m.sum()*1000,
                frequencies_Hz=freq,first_Hz=freq[0],max_relative_residual=residual.max(),
                mass_orthogonality_error=orth,
                scope="No damping, preload or attached components. Eigenvectors give relative shapes, not operating amplitude.")

if __name__=="__main__": run(solve)
