"""Process demand and drive calculations. Explicit units, no embedded design factors or material tables."""
import math as m
from fractions import Fraction
from caseio import check,count,scalar,fields,run

def pos(d,keys):
    return [scalar(d[k],0) for k in keys.split()]

def nonneg(v):
    check(scalar(v)>=0,"negative magnitude")
    return v

def eff(v):
    check(scalar(v,0)<=1,"efficiency greater than one")
    return v

def rolling(d,evidence):
    keys="entry_mm exit_mm width_mm radius_mm mean_plane_flow_MPa pressure_factor lever_fraction roll_rpm"
    fields(d,"model "+keys+" bite_mu efficiency")
    h0,h,w,R,Y,Q,lever,rpm=pos(d,keys)
    delta=h0-h
    check(0<delta<2*R and lever<=1,"invalid reduction or lever arm")
    mu=nonneg(d["bite_mu"])
    L=m.sqrt(delta*R-delta**2/4)
    angle=m.atan2(L,R-delta/2)
    force=Y*w*L*Q
    torque=force*lever*L/1000
    return dict(draft_mm=delta,log_strain=m.log(h0/h),contact_mm=L,bite_angle_deg=m.degrees(angle),
                bite_margin=mu-m.tan(angle),max_draft_no_tension_mm=2*R*(1-1/m.sqrt(1+mu**2)),
                separating_N=force,per_roll_Nm=torque,two_roll_input_kW=2*torque*rpm*m.pi/30000/eff(d["efficiency"]),
                scope="Symmetric rigid rolls, no tension, constant width and prescribed pressure and lever factors.")

def drawing(d,evidence):
    fields(d,"model entry_mm exit_mm final_m_s reduction_limit passes")
    initial,final,speed=pos(d,"entry_mm exit_mm final_m_s")
    limit=scalar(d["reduction_limit"],0,1)
    check(initial>final,"entry must exceed final diameter")
    # Compare areas directly, including equality at an exact pass boundary.
    ratio=(Fraction(str(final))/Fraction(str(initial)))**2
    retained=1-Fraction(str(limit))
    check(retained**500<=ratio,"too many passes for this sizing model")
    lower,n=0,500
    while n-lower>1:
        middle=(lower+n)//2
        if retained**middle<=ratio: n=middle
        else: lower=middle
    passes=d["passes"]
    check(len(passes) in (1,n),"give one common process case or one per pass: "+str(n))
    records=[]; dia=initial
    for j in range(n):
        p=passes[min(j,len(passes)-1)]
        fields(p,"mean_flow_MPa exit_flow_MPa half_angle_deg mu redundant_factor back_MPa efficiency")
        Y,Ye,alpha,phi=pos(p,"mean_flow_MPa exit_flow_MPa half_angle_deg redundant_factor")
        check(alpha<90 and phi>=1,"invalid die angle or work factor")
        exit_dia=final if j==n-1 else initial*(final/initial)**((j+1)/n)
        strain=2*m.log(dia/exit_dia)
        area=m.pi*exit_dia**2/4
        V=speed*(final/exit_dia)**2
        stress=Y*phi*strain*(1+nonneg(p["mu"])/m.tan(m.radians(alpha)))+nonneg(p["back_MPa"])
        records.append(dict(pass_number=j+1,entry_mm=dia,exit_mm=exit_dia,reduction=1-(exit_dia/dia)**2,
                    exit_m_s=V,stress_MPa=stress,stress_to_exit_flow=stress/Ye,pull_N=stress*area,
                    gross_pull_input_kW=stress*area*V/(1000*eff(p["efficiency"]))))
        dia=exit_dia
    evidence.records("passes.csv",records)
    return dict(pass_count=n,passes=records,max_flow_ratio=max(p["stress_to_exit_flow"] for p in records),
        max_reduction=max(p["reduction"] for p in records),common_properties=len(passes)==1,
        scope="Equal area reductions, constant volume flux, approximate work model. Gross section pull includes back tension. Verify each die and interstand tension independently.")

def cylinder(d,evidence):
    fields(d,"model bore_mm rod_mm stroke_mm phases pump_efficiency","ambient_C heat_rejection_W_K")
    bore,rod,stroke=pos(d,"bore_mm rod_mm stroke_mm")
    check(bore>rod,"rod must be smaller than bore")
    full=m.pi*bore*bore/4; ann=full-m.pi*rod*rod/4
    eta=eff(d["pump_efficiency"])
    records=[]; time=0.; position=Fraction(0); work=energy=0.
    for stage in d["phases"]:
        fields(stage,"name direction travel_mm duration_s supply_MPa return_MPa seal_N required_N")
        direction=stage["direction"]
        check(direction in ("extend","retract"),"use extend or retract, use zero distance for dwell")
        sign=1 if direction=="extend" else -1
        A,B=(full,ann) if sign==1 else (ann,full)
        t=scalar(stage["duration_s"],0); distance=nonneg(stage["travel_mm"])
        ps=nonneg(stage["supply_MPa"]); pr=nonneg(stage["return_MPa"])
        available=ps*A-pr*B-nonneg(stage["seal_N"])
        required=nonneg(stage["required_N"])
        position+=sign*Fraction(str(distance)); time+=t
        check(0<=position<=Fraction(str(stroke)),"outside cylinder travel")
        q=A*distance/t*6e-5; qr=B*distance/t*6e-5
        power=ps*q/60/eta
        energy+=power*t*1000; work+=available*distance*.001
        records.append(dict(name=stage["name"],time_s=time,position_mm=float(position),duration_s=t,available_N=available,
            force_margin_N=available-required,inlet_L_min=q,return_L_min=qr,pump_input_kW=power))
    check(records and position==0,"provide a closed cycle beginning fully retracted")
    evidence.records("cycle.csv",records)
    answer=dict(phases=records,cycle_s=time,cycles_min=60/time,peak_inlet_L_min=max(s["inlet_L_min"] for s in records),
           peak_return_L_min=max(s["return_L_min"] for s in records),peak_pump_kW=max(s["pump_input_kW"] for s in records),
           minimum_force_margin_N=min(s["force_margin_N"] for s in records),
           input_J=energy,available_work_J=work,average_loss_W=(energy-work)/time,
           scope="Quasi-static matched supply at specified chamber pressures, no leakage or dwell bypass. Excludes surge, inertia, buckling and stored energy.")
    if "ambient_C" in d or "heat_rejection_W_K" in d:
        answer["estimated_equilibrium_C"]=scalar(d["ambient_C"])+answer["average_loss_W"]/scalar(d["heat_rejection_W_K"],0)
    return answer

def screw(d,evidence):
    keys="lead_mm travel_speed_mm_s translating_kg acceleration_mm_s2 ratio motor_inertia_kg_m2"
    fields(d,"model "+keys+" external_N screw_inertia_kg_m2 screw_efficiency gear_efficiency")
    lead,v,mass,acc,i,Jm=pos(d,keys)
    ext=nonneg(d["external_N"]); Js=nonneg(d["screw_inertia_kg_m2"])
    r=lead/2000/m.pi; a=acc/1000; rpm=v*60/lead
    eta=eff(d["screw_efficiency"]); eg=eff(d["gear_efficiency"])
    steady=ext*r/(eta*eg*i)
    extra=((mass*a*r/eta+Js*a/r)/(eg*i)+Jm*i*a/r)
    return dict(screw_rpm=rpm,motor_rpm=rpm*i,reflected_kg_m2=(Js+mass*r*r)/i**2,
            load_to_rotor_inertia=(Js+mass*r*r)/(i*i*Jm),steady_motor_Nm=steady,
            acceleration_component_Nm=extra,accelerating_motor_Nm=steady+extra,
            axial_thrust_N=ext+mass*a,steady_motor_W=steady*rpm*i*m.pi/30,
            scope="Forward motoring, ideal kinematics. Verify speed limits, column, thrust bearings, preload, deceleration and regeneration.")

def drive(d,evidence):
    fields(d,"model ratio efficiency segments","bearing_type dynamic_rating_N")
    i=scalar(d["ratio"],0); eta=eff(d["efficiency"])
    b="bearing_type" in d or "dynamic_rating_N" in d
    if b:
        C=scalar(d["dynamic_rating_N"],0)
        p={"ball":3.0,"roller":10/3}[d["bearing_type"]]
    time=total_rev=damage=energy=torque2=0.; samples=[]
    for s in d["segments"]:
        fields(s,"duration_s output_rpm demand_Nm"+(" equivalent_bearing_N bearing_rpm" if b else ""))
        dt=scalar(s["duration_s"],0)
        w=scalar(s["output_rpm"])*m.pi/30
        load=scalar(s["demand_Nm"])
        torque=load/i*(eta if load*w<0 else 1/eta)
        power=w*i*torque
        samples.append(dict(start_s=time,duration_s=dt,motor_Nm=torque,motor_rpm=s["output_rpm"]*i,motor_W=power))
        torque2+=dt*torque**2; time+=dt; energy+=dt*power
        if b:
            rev=abs(scalar(s["bearing_rpm"]))*dt/60
            P=nonneg(s["equivalent_bearing_N"])
            total_rev+=rev; damage+=rev*(P/C)**p/1.e6
    check(time>0,"no duty segments")
    evidence.records("segments.csv",samples)
    result=dict(segments=samples,duration_s=time,peak_abs_motor_Nm=max(abs(s["motor_Nm"]) for s in samples),
                peak_abs_motor_rpm=max(abs(s["motor_rpm"]) for s in samples),rms_motor_Nm=m.sqrt(torque2/time),
                net_motor_J=energy,braking_J=sum(max(0,-s["motor_W"])*s["duration_s"] for s in samples),
                scope="Piecewise constant duty. Supply total torque including acceleration. RMS is a thermal screening proxy only.")
    if b:
        check(damage>0,"no loaded bearing rotations, assess static load")
        result.update(basic_L10_h=time/(3600*damage),equivalent_N=C*(1e6*damage/total_rev)**(1/p))
    return result

def solve(c, out, base):
    from solver_records import Evidence

    return compute(c, Evidence(out))


def compute(c, evidence):
    """Run one explicit machine sizing model. Physical units are encoded in field names."""
    models={k.__name__:k for k in [rolling,drawing,cylinder,screw,drive]}
    check(c["model"] in models,"choose "+", ".join(models))
    from process_checks import assess

    return assess(c,dict(model=c["model"],**models[c["model"]](c,evidence)))

if __name__=="__main__": run(solve)
