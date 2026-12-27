"""Mission survival, component sensitivities, life quantiles and independent demonstration results."""
import math
from caseio import check,count,fields,run,scalar
from dfx_common import txt,rows,unique,lower_bound,output

def solve(c,out,base):
    """Evaluate an independent, nonrepairable series/parallel block diagram and/or completed mission trials."""
    fields(c,"mission_h target confidence basis","model independence trials")
    t=scalar(c["mission_h"],0)
    target=scalar(c["target"],0,1); conf=scalar(c["confidence"],0,1)
    txt(c["basis"])
    check("model" in c or "trials" in c,"provide a model or independent completed trial results")
    result=dict(mission_h=t,target=target,confidence=conf,
                zero_failure_trials_required=math.ceil(math.log1p(-conf)/math.log(target)),
                scope="Model predictions and independent mission demonstration are separate. No field life, safety rating or dependency validation.")
    if "model" in c:
        txt(c.get("independence"))
        leaves={}; seen=set()
        def parse(node):
            if "series" in node or "parallel" in node:
                key="series" if "series" in node else "parallel"
                fields(node,key)
                children=[parse(q) for q in rows(node[key])]
                check(len(children)>=2,"require at least two independent child blocks")
                return key,children
            fields(node,"id source","rate_per_h eta_h beta")
            name=unique(node["id"],seen); txt(node["source"])
            if "rate_per_h" in node:
                fields(node,"id source rate_per_h")
                scale=1/scalar(node["rate_per_h"],0); shape=1.
            else:
                fields(node,"id source eta_h beta")
                scale=scalar(node["eta_h"],0); shape=scalar(node["beta"],0)
            check(math.isfinite(scale),"invalid scale")
            leaves[name]=(scale,shape,node["source"])
            return name
        root=parse(c["model"])
        # Carry survival and failure probabilities separately for low probabilities.
        def evaluate(node,h,override=None):
            if isinstance(node,str):
                if override and override[0]==node: return override[1],1-override[1]
                scale,shape,_=leaves[node]
                try: hazard=(h/scale)**shape
                except OverflowError: hazard=math.inf
                return math.exp(-hazard),-math.expm1(-hazard)
            key,children=node
            pairs=[evaluate(x,h,override) for x in children]
            i=0 if key=="series" else 1
            product=math.prod(x[i] for x in pairs)
            complement=1. if any(x[i]==0 for x in pairs) else -math.expm1(math.fsum(
                math.log1p(-x[1-i]) if x[i]>.5 else math.log(x[i]) for x in pairs))
            return (product,complement) if i==0 else (complement,product)
        r,f=evaluate(root,t)
        def life(survival):
            # Bracket and bisect in log hours to span very different characteristic lives.
            lo=-700.; hi=700.
            if not evaluate(root,math.exp(lo))[0]>=survival>=evaluate(root,math.exp(hi))[0]: return None
            for _ in range(78):
                mid=(lo+hi)/2
                if evaluate(root,math.exp(mid))[0]>survival: lo=mid
                else: hi=mid
            return math.exp((lo+hi)/2)
        parts=[]
        for k,(eta,beta,source) in leaves.items():
            ri,fi=evaluate(k,t)
            importance=evaluate(root,t,(k,1))[0]-evaluate(root,t,(k,0))[0]
            parts.append(dict(id=k,eta_h=eta,beta=beta,survival=ri,failure_probability=fi,
                              birnbaum_importance=importance,ideal_improvement=fi*importance,source=source))
        parts.sort(key=lambda x:-x["ideal_improvement"])
        output(out,"contributors.csv",parts)
        output(out,"survival.csv",[dict(hours=h,survival=y,failure_probability=z) for i in range(101)
                                for h in [t*(i/100)] for y,z in [evaluate(root,h)]])
        result.update(predicted_survival=r,predicted_failure_probability=f,prediction_margin=r-target,
                      zero_failure_plan_probability_at_prediction=r**result["zero_failure_trials_required"],
                      b10_h=life(.90),target_life_h=life(target),contributors=parts)
    if "trials" in c:
        a=c["trials"]; fields(a,"completed failed source independent identical_mission")
        n=count(a["completed"],1,10**9); bad=count(a["failed"],0,n); txt(a["source"])
        check(a["independent"] is True and a["identical_mission"] is True,"use a suitable model for dependent, censored or dissimilar trials")
        l=lower_bound(n-bad,n,conf)
        result.update(completed=n,failed=bad,observed_fraction=(n-bad)/n,demonstrated_lower_bound=l,
                      demonstration_margin=l-target)
    return result

if __name__=="__main__": run(solve)
