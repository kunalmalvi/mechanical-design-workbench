"""Discrete two-objective section selection plus optional OpenMDAO sizing and SALib sensitivity."""

import math
from caseio import check, count, scalar, fields, run
from dfx_common import txt, output, rows, unique


def solve(c, out, base):
    """Rectangular cantilever, transverse tip load, linear elastic bending in mm, N and MPa."""
    fields(
        c,
        "length_mm force_N max_tip_mm allowable_MPa materials sections currency",
        "continuous sobol",
    )
    L, P, lim, allow = [
        scalar(c[k], 0) for k in ("length_mm", "force_N", "max_tip_mm", "allowable_MPa")
    ]
    txt(c["currency"])
    seen = set()
    mats = {}
    for m in rows(c["materials"]):
        fields(m, "id E_MPa density_kg_m3 cost_kg limit_MPa source")
        unique(m["id"], seen)
        txt(m["source"])
        mats[m["id"]] = [
            scalar(m[k], 0) for k in ("E_MPa", "density_kg_m3", "cost_kg", "limit_MPa")
        ]

    def evaluate(material, w, h):
        E, rho, rate, cap = mats[material]
        mass = w * h * L * rho * 1.0e-9
        stress = 6 * P * L / (w * h**2)
        disp = 4 * P * L**3 / (E * w * h**3)
        return dict(
            material=material,
            width_mm=w,
            height_mm=h,
            mass_kg=mass,
            cost=mass * rate,
            stress_MPa=stress,
            tip_mm=disp,
            feasible=stress <= min(allow, cap) and disp <= lim,
        )

    options = []
    for s in rows(c["sections"]):
        w, h = [scalar(x, 0) for x in s]
        options.extend(evaluate(k, w, h) for k in mats)
    front = []
    best = math.inf
    for a in sorted((v for v in options if v["feasible"]), key=lambda d: (d["mass_kg"], d["cost"])):
        if a["cost"] < best:
            front.append(a)
            best = a["cost"]
    output(out, "candidates.csv", options)
    if front:
        output(out, "frontier.csv", front)
    ans = dict(
        feasible_count=sum(x["feasible"] for x in options),
        frontier=front,
        currency=c["currency"],
        scope="Tip-load bending screen. No joint, shear, local instability, manufacturing, fatigue or dynamic verification.",
    )
    if "continuous" in c:
        import openmdao.api as om

        q = c["continuous"]
        fields(q, "material width_mm height_bounds_mm")
        mat = q["material"]
        E, rho, rate, cap = mats[mat]
        w = scalar(q["width_mm"], 0)
        lo, hi = map(scalar, q["height_bounds_mm"])
        check(0 < lo < hi, "height interval")
        exact = max(
            lo,
            (4 * P * L**3 / (E * w * lim)) ** (1 / 3),
            (6 * P * L / (min(cap, allow) * w)) ** 0.5,
        )
        check(exact <= hi, "infeasible continuous bounds")
        prob = om.Problem(reports=False, work_dir=out.resolve())
        prob.model.add_subsystem(
            "section",
            om.ExecComp(
                ["weight=factor*h", "bend=u/h**2", "flex=v/h**3"],
                do_coloring=False,
                factor=w * L * rho * 1.0e-9,
                h=hi,
                u=6 * P * L / w,
                v=4 * P * L**3 / (E * w),
            ),
            promotes=["*"],
        )
        prob.driver = om.ScipyOptimizeDriver(optimizer="SLSQP", disp=False, tol=1.0e-10)
        prob.model.add_design_var("h", lower=lo, upper=hi, ref=hi)
        prob.model.add_objective("weight", ref=w * L * hi * rho * 1e-9)
        prob.model.add_constraint("bend", upper=min(allow, cap), ref=min(allow, cap))
        prob.model.add_constraint("flex", upper=lim, ref=lim)
        prob.setup()
        try:
            check(prob.run_driver().success, "OpenMDAO optimizer did not converge")
            optimum = float(prob.get_val("h").item())
            check(math.isclose(optimum, exact, rel_tol=1e-5), "optimizer and algebra disagree")
        finally:
            prob.cleanup()
        ans.update(optimized_height_mm=optimum, analytical_height_mm=exact)
    if "sobol" in c:
        import numpy as np
        from SALib.sample import sobol as sample
        from SALib.analyze import sobol as analyze

        q = c["sobol"]
        fields(q, "bounds n seed")
        names = ["force_N", "length_mm", "E_MPa", "width_mm", "height_mm"]
        fields(q["bounds"], " ".join(names))
        bounds = [q["bounds"][k] for k in names]
        for a, b in bounds:
            check(0 < scalar(a) < scalar(b), "positive independent uniform ranges required")
        n = count(q["n"], 128, 65536)
        check(n & (n - 1) == 0, "use a power of two")
        seed = count(q["seed"], 1, 2**31 - 1)
        problem = dict(num_vars=5, names=names, bounds=bounds)
        f, l, e, w, h = sample.sample(problem, n, calc_second_order=False, seed=seed).T
        y = 4 * f * l**3 / (e * w * h**3)
        check(np.isfinite(y).all() and np.std(y) > 0, "invalid sensitivity response")
        indices = analyze.analyze(problem, y, calc_second_order=False, seed=seed)
        ans["tip_sensitivity"] = [
            dict(
                input=k,
                **{field: float(indices[field][i]) for field in ["S1", "ST", "S1_conf", "ST_conf"]},
            )
            for i, k in enumerate(names)
        ]
        output(out, "sensitivity.csv", ans["tip_sensitivity"])
    return ans


if __name__ == "__main__":
    run(solve)
