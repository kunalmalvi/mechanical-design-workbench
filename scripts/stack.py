"""Linear stack in mm with signed sensitivities, asymmetric limits and optional process covariance."""
import numpy as np
from decimal import Decimal
from scipy.special import ndtr
from caseio import run,fields,scalar,count,check

def solve(c,out,base):
    """Bound a linear stack. Only estimate yield if every term has explicit Gaussian process data."""
    fields(c,"terms limits_mm","correlation seed samples")
    terms=c["terms"]
    check(0<len(terms)<=200,"require 1 to 200 terms")
    lo,hi=c["limits_mm"]
    check(lo is not None or hi is not None,"give at least one acceptance limit")
    lo=-np.inf if lo is None else scalar(lo)
    hi=np.inf if hi is None else scalar(hi)
    check(lo<hi,"reversed limits")
    names=[]; a=[]; nom=[]; low=[]; high=[]; means=[]; sig=[]
    for d in terms:
        fields(d,"name coefficient nominal_mm lower_mm upper_mm","mean_mm sigma_mm")
        key=d["name"]
        check(isinstance(key,str) and key.strip() and key not in names,"combine repeated dimensions")
        names.append(key); a.append(scalar(d["coefficient"])); nom.append(scalar(d["nominal_mm"]))
        low.append(scalar(d["lower_mm"])); high.append(scalar(d["upper_mm"]))
        check(low[-1]<=nom[-1]<=high[-1] and a[-1]!=0,"require absolute min <= nominal <= max, nonzero coefficient")
        if "mean_mm" in d or "sigma_mm" in d:
            means.append(scalar(d["mean_mm"])); sig.append(scalar(d["sigma_mm"],0))
    a=np.array(a)
    bounds=np.sort(np.array([low,high])*a,axis=0)
    # Decimal arithmetic prevents binary cancellation from flipping acceptance at a limit.
    pairs=[sorted([Decimal(str(k))*Decimal(str(x)) for x in (l,h)])
           for k,l,h in zip(a,low,high)]
    left,right=[float(sum(col)) for col in zip(*pairs)]
    nominal=float(sum(Decimal(str(k))*Decimal(str(x)) for k,x in zip(a,nom)))
    result=dict(nominal_mm=nominal,worst_case_mm=[left,right],
                inside_limits=bool(left>=lo and right<=hi),
                width_contributions_mm=dict(zip(names,bounds[1]-bounds[0])),
                model="independent dimensional bounds, linear signed stack")
    if not sig:
        check(not set(c).intersection(["seed","samples","correlation"]),"missing process data")
        return result
    n=len(a)
    check(len(sig)==n,"give mean and sigma for every term")
    corr=np.array(c.get("correlation",np.eye(n)),float)
    check(corr.shape==(n,n) and np.isfinite(corr).all() and np.allclose(corr,corr.T,atol=1e-12,rtol=0)
          and np.allclose(corr.diagonal(),1,atol=1e-12,rtol=0) and np.linalg.eigvalsh(corr).min()>=-1e-12,
          "invalid correlation matrix")
    cov=np.outer(sig,sig)*corr
    mean=a@means; variance=a@cov@a
    check(variance>0,"zero stack variance, check dependency model")
    sd=variance**.5
    tail=ndtr((lo-mean)/sd)+ndtr((mean-hi)/sd)
    seed=count(c.get("seed",42),0,2**32-1); N=count(c.get("samples",100000),100,2000000)
    # A linear projection of a multivariate Gaussian is exactly Gaussian.
    sample=np.random.default_rng(seed).normal(mean,sd,N)
    fails=int(((sample<lo)|(sample>hi)).sum())
    result["untruncated_normal"]=dict(mean_mm=mean,sigma_mm=sd,tail_probability=tail,
        signed_variance_contributions_mm2=dict(zip(names,a*(cov@a))),seed=seed,samples=N,
        outside=fails,percentiles_1_50_99_mm=np.percentile(sample,[1,50,99]),
        assumptions="Gaussian process without parts screening. Correlation defaults to identity. Estimates are conditional on inputs.")
    return result

if __name__=="__main__": run(solve)
