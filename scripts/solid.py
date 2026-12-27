"""Small-strain isotropic elasticity on straight-sided quadratic tetrahedra. mm, N, MPa."""
from pathlib import Path
import sys, subprocess, itertools, warnings
import numpy as np
from scipy import sparse as sp
from scipy.sparse.linalg import spsolve,MatrixRankWarning
from boundaries import orient_exterior, catalog, identify
from caseio import run, fields, scalar, check, sha, dump

EDGES=np.array([[0,1],[1,2],[2,0],[0,3],[1,3],[2,3]])
def read_mesh(path):
    lines=path.read_text().splitlines()
    check(lines[1].startswith("2.2 0"),"require ASCII msh 2.2")
    i=lines.index("$Nodes")+1
    nodes={int(k):[float(a),float(b),float(c)] for k,a,b,c in
           (l.split() for l in lines[i+1:i+1+int(lines[i])])}
    i=lines.index("$Elements")+1
    tets=[]; tags=set(); faces=[]; ids=[]
    for s in lines[i+1:i+1+int(lines[i])]:
        _,typ,n,*v=map(int,s.split())
        if typ==4:
            tags.add(v[1]); tets.append(v[n:])
        elif typ==2:
            ids.append(v[1]); faces.append(v[n:])
        else: check(typ in (1,15),"unexpected element type")
    check(len(tags)==1 and len(tets)>0,"require one meshed volume, export one part")
    used, t=np.unique(np.array(tets).ravel(),return_inverse=True)
    t=t.reshape(-1,4)
    f=np.searchsorted(used,faces)
    check(np.all(f<len(used)) and np.array_equal(used[f],faces),"stray surface outside volume")
    all_tri=np.sort(t[:,list(itertools.combinations(range(4),3))].reshape(-1,3),axis=1)
    tri,counts=np.unique(all_tri,axis=0,return_counts=True)
    check(np.max(counts)<=2 and len(tri[counts==1])==len(f) and
          np.array_equal(tri[counts==1],np.unique(np.sort(f,axis=1),axis=0)),"unmatched exterior")
    x=np.array([nodes[k] for k in used])
    f=orient_exterior(x,t,f)
    edges,idx=np.unique(np.sort(t[:,EDGES].reshape(-1,2),axis=1),axis=0,return_inverse=True)
    mids={tuple(e):i+len(x) for i,e in enumerate(edges)}
    fm=np.array([[mids[tuple(sorted((a,b)))] for a,b in itertools.combinations(q,2)] for q in f])
    return (np.vstack([x,x[edges].mean(1)]),np.column_stack([t,len(x)+idx.reshape(-1,6)]),
            np.column_stack([f,fm]),np.array(ids))

def strain_matrix(g,l):
    # gradients of quadratic shape functions in physical coordinates
    d=np.concatenate((g*(4*l-1)[None,:,None],
            4*(l[EDGES[:,0]][None,:,None]*g[:,EDGES[:,1]]+
               l[EDGES[:,1]][None,:,None]*g[:,EDGES[:,0]])),axis=1)
    b=np.zeros((len(d),6,30))
    for i in range(3):
        j=(i+1)%3
        b[:,i,i::3]=d[:,:,i]
        b[:,i+3,i::3]=d[:,:,j]
        b[:,i+3,j::3]=d[:,:,i]
    return b

def assemble(x,t,E,nu):
    check(len(x)<=22000,"over 66000 DOF, use a larger solver or coarsen for scoping")
    G=E/(2*(1+nu))
    C=G*np.diag([2.,2,2,1,1,1])
    C[:3,:3]+=2*G*nu/(1-2*nu)
    J=x[t[:,1:4]]-x[t[:,0,None]]
    v=np.linalg.det(J)/6
    check(np.all(v>0),"nonpositive Jacobian")
    g=np.linalg.inv(J).transpose(0,2,1)
    g=np.concatenate((-g.sum(axis=1,keepdims=True),g),axis=1)
    dofs=(t[:,:,None]*3+np.arange(3)).reshape(-1,30).astype(np.int32)
    b=(5-np.sqrt(5))/20
    gps=b+np.eye(4)*(1-4*b)
    K=sp.csr_matrix((3*len(x),)*2)
    for start in range(0,len(t),2000):
        sl=slice(start,start+2000)
        ke=0
        for l in gps:
            B=strain_matrix(g[sl],l)
            ke=ke+B.transpose(0,2,1)@(C@B)
        ke*=v[sl,None,None]/4
        q=dofs[sl]
        K+=sp.coo_matrix((ke.ravel(),(np.repeat(q,30,axis=1).ravel(),
                  np.tile(q,(1,30)).ravel())),shape=K.shape).tocsr()
    return K,v,g,dofs,C,gps

def apply(x,f,ids,c,out,modal=False):
    tr=x[f[:,:3]]
    area,index=catalog(tr,ids)
    dump(out/"surfaces.json",index)
    if c.get("mesh_only",False):
        return index
    fixed=np.zeros_like(x,dtype=bool); F=np.zeros_like(x); report=[]
    for key,item in [("axes",d) for d in c["supports"]]+[("force_N",d) for d in c["loads"]]:
        fields(item,key,"box_mm surfaces plane")
        check(sum(k in item for k in ("surfaces","box_mm","plane"))==1,"select exactly one boundary method")
        if "plane" in item:
            tag=identify(index,item["plane"])
            mask=ids==tag
        elif "surfaces" in item:
            tags=item["surfaces"]
            check(isinstance(tags,list) and all(type(t) is int for t in tags) and len(tags)>0 and set(tags)<=set(ids),"unknown face ID")
            mask=np.isin(ids,tags)
        else:
            box=np.array(item["box_mm"],float)
            check(box.shape==(2,3) and np.all(box[0]<=box[1]),"bad box")
            inside=((tr>=box[0]-1e-7)&(tr<=box[1]+1e-7)).all((1,2))
            mask=np.isin(ids,[j for j in np.unique(ids) if inside[ids==j].all()])
        check(mask.any(),"empty boundary, inspect surfaces.json")
        a=area[mask]
        report.append(dict(selection=item,area_mm2=a.sum(),surface_ids=np.unique(ids[mask]),triangles=int(mask.sum()),
                           centroid_mm=np.average(tr[mask].mean(1),axis=0,weights=a)))
        if key=="axes":
            check(item[key] and set(item[key])<=set("xyz"),"use axes xyz or a subset")
            for ax in item[key]: fixed[f[mask],"xyz".index(ax)]=True
        else:
            p=np.array([scalar(z) for z in item[key]])
            check(p.shape==(3,) and np.linalg.norm(p)>0,"give nonzero total force xyz")
            # Consistent traction on quadratic triangles: zero at vertices, 1/3 at each midpoint.
            np.add.at(F,f[mask,3:],a[:,None,None]*p/(3*a.sum()))
    dump(out/"boundaries.json",report)
    check(not np.any(fixed & (F!=0)),"force applied on fixed component")
    constrained=np.argwhere(fixed)
    r=x[constrained[:,0]]-x.mean(0)
    e=np.eye(3)[constrained[:,1]]
    check(len(r)>=6 and np.linalg.matrix_rank(np.c_[e,np.cross(r,e)])==6,"unrestrained rigid mode")
    if not modal: check(np.linalg.norm(F)>0,"zero net nodal loading")
    return fixed,F

def write_deck(path,x,t,E,nu,fixed,F):
    with path.open("w") as fp:
        print("*NODE",file=fp)
        for i,row in enumerate(x): print(i+1,*row,sep=",",file=fp)
        print("*ELEMENT,TYPE=C3D10,ELSET=SOLID",file=fp)
        for i,row in enumerate(t): print(i+1,*(row+1),sep=",",file=fp)
        print(f"*MATERIAL,NAME=MAT\n*ELASTIC\n{E},{nu}\n*SOLID SECTION,ELSET=SOLID,MATERIAL=MAT\n*BOUNDARY",file=fp)
        for i,j in np.argwhere(fixed): print(i+1,j+1,j+1,0.,sep=",",file=fp)
        print("*STEP\n*STATIC\n*CLOAD",file=fp)
        for i,j in np.argwhere(F!=0): print(i+1,j+1,F[i,j],sep=",",file=fp)
        print("*NODE FILE\nU,RF\n*EL FILE\nS\n*END STEP",file=fp)

def vtk(path,x,t,u,vm):
    with path.open("w") as fp:
        fp.write(f"# vtk DataFile Version 3.0\nelasticity mm MPa\nASCII\nDATASET UNSTRUCTURED_GRID\nPOINTS {len(x)} double\n")
        np.savetxt(fp,x)
        fp.write(f"CELLS {len(t)} {11*len(t)}\n")
        np.savetxt(fp,np.c_[np.full(len(t),10),t],fmt="%d")
        fp.write(f"CELL_TYPES {len(t)}\n"+"24\n"*len(t))
        fp.write(f"POINT_DATA {len(x)}\nVECTORS displacement_mm double\n")
        np.savetxt(fp,u)
        fp.write(f"CELL_DATA {len(t)}\nSCALARS max_gauss_vonMises_MPa double\nLOOKUP_TABLE default\n")
        np.savetxt(fp,vm)

def mesh_part(c,out,base):
    src=(base/c["step"]).resolve()
    with (out/"mesh.log").open("w") as log:
        subprocess.run([sys.executable,str(Path(__file__).with_name("mesh.py")),str(src),
                        str(out/"mesh.msh"),str(scalar(c["h_mm"],0))],
                        check=True,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    x,t,faces,ids=read_mesh(out/"mesh.msh")
    return src,x,t,faces,ids

def solve(c,out,base):
    """Mesh and solve one STEP solid. Inspect surfaces.json and boundaries.json for actual load locations."""
    if c.get("mesh_only") is True:
        fields(c,"step h_mm mesh_only")
    else:
        fields(c,"step h_mm E_MPa nu supports loads")
    src,x,t,faces,ids=mesh_part(c,out,base)
    if c.get("mesh_only"):
        return dict(mesh_only=True,source_sha256=sha(src),nodes=len(x),elements=len(t),
                    surfaces=apply(x,faces,ids,c,out))
    E=scalar(c["E_MPa"],0); nu=scalar(c["nu"],-1,.499)
    fixed,F=apply(x,faces,ids,c,out)
    write_deck(out/"solid.inp",x,t,E,nu,fixed,F)
    K,v,g,dofs,C,gps=assemble(x,t,E,nu)
    free=~fixed.ravel()
    u=np.zeros(x.size)
    with warnings.catch_warnings():
        warnings.simplefilter("error",MatrixRankWarning)
        u[free]=spsolve(K[free][:,free].tocsc(),F.ravel()[free])
    R=(K@u).reshape(-1,3)-F
    residual=np.linalg.norm(R[~fixed])/np.linalg.norm(F)
    R[~fixed]=0
    balance=np.linalg.norm((F+R).sum(0))/np.linalg.norm(F,axis=1).sum()
    moment=np.cross(x-x.mean(0),F+R).sum(0)
    moment_ratio=np.linalg.norm(moment)/(np.linalg.norm(F,axis=1).sum()*np.linalg.norm(np.ptp(x,axis=0)))
    check(max(residual,balance,moment_ratio)<1e-6 and np.isfinite(u).all(),"unbalanced or singular solve")
    sigma=np.stack([((C@strain_matrix(g,l))@u[dofs,None])[:,:,0] for l in gps],axis=1)
    a,b,d,xy,yz,zx=np.moveaxis(sigma,2,0)
    vm=np.sqrt(.5*((a-b)**2+(b-d)**2+(d-a)**2)+3*(xy**2+yz**2+zx**2))
    U=u.reshape(-1,3); mag=np.linalg.norm(U,axis=1)
    i,j=np.unravel_index(vm.argmax(),vm.shape)
    vtk(out/"field.vtk",x,t,U,vm.max(1))
    np.savez_compressed(out/"solution.npz",x_mm=x,tet10=t,U_mm=U,F_N=F,R_N=R,
                        gauss_barycentric=gps,stress_MPa_xx_yy_zz_xy_yz_zx=sigma,vm_MPa=vm,volume_mm3=v)
    return dict(method="T10, linear isotropic, small strain, planar facets, 4 Gauss points",
                source_sha256=sha(src),nodes=len(x),elements=len(t),mesh_volume_mm3=v.sum(),
                minimum_tet_volume_mm3=v.min(),force_N=F.sum(0),reaction_N=R.sum(0),
                imbalance_ratio=balance,moment_error_Nmm=moment,moment_error_ratio=moment_ratio,free_residual_ratio=residual,
                max_displacement_mm=mag.max(),at_node_mm=x[mag.argmax()],
                peak_gauss_vm_MPa=vm.max(),peak_location_mm=gps[j]@x[t[i,:4]],
                work_compliance_Nmm=u@F.ravel(),analysis="Single mesh. Review supports, singularities and convergence.")

if __name__=="__main__": run(solve)
