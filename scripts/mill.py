"""Closed sizing loop for a two-roll stand with one geared drive per roll."""

import math, itertools
from caseio import run, fields, check, scalar
from dfx_common import rows, unique, txt, output
from process import rolling


def solve(c, out, base):
    keys = "barrel_mm support_span_mm E_MPa allowable_MPa max_bow_mm design_factor minimum_L10_h"
    fields(c, keys + " process bearings drives basis currency")
    txt(c["basis"])
    txt(c["currency"])
    barrel, span, E, limit, bow, factor, life = [scalar(c[k], 0) for k in keys.split()]
    proc = c["process"]
    check(proc["model"] == "rolling", "rolling input required")
    p = rolling(proc, out)
    R = proc["radius_mm"]
    speed = proc["roll_rpm"]
    check(proc["width_mm"] <= barrel < span and factor >= 1, "geometry or design factor")
    F = p["separating_N"] * factor
    torque = p["per_roll_Nm"] * factor
    M = F * span / 4
    catalog = rows(c["bearings"])
    drives = rows(c["drives"])
    for items, numeric in (
        (catalog, "bore_mm width_mm outer_mm dynamic_N static_N price"),
        (drives, "ratio rpm_min rpm_max rated_kW output_Nm price"),
    ):
        seen = set()
        for part in items:
            fields(part, numeric + " id source")
            unique(part["id"], seen)
            txt(part["source"])
            for k in numeric.split():
                scalar(part[k], 0)
    history = []
    for b, d in itertools.product(catalog, drives):
        dia = b["bore_mm"]
        rpm = d["ratio"] * speed
        check(
            b["outer_mm"] > dia and d["rpm_max"] >= d["rpm_min"],
            "catalog dimensions or speed limits",
        )
        I = math.pi * dia**4 / 64
        stress = math.hypot(
            32 * M / (math.pi * dia**3), math.sqrt(3) * 16 * torque * 1000 / (math.pi * dia**3)
        )
        bend = F * span**3 / (48 * E * I)
        L10 = (2 * b["dynamic_N"] / F) ** (10 / 3) * 1e6 / (60 * speed)
        checks = dict(
            bite=p["bite_margin"] > 0,
            shoulder=dia < 2 * R,
            space=b["width_mm"] < span - barrel,
            bearing_clearance=b["outer_mm"] < 2 * R + proc["exit_mm"],
            strength=stress <= limit,
            stiffness=bend <= bow,
            rating=L10 >= life,
            static=b["static_N"] >= F / 2,
            speed=d["rpm_min"] <= rpm <= d["rpm_max"],
            gearbox=d["output_Nm"] >= torque,
            power=d["rated_kW"] >= p["two_roll_input_kW"] * factor / 2,
        )
        rejected = [k for k, v in checks.items() if not v]
        history.append(
            dict(
                bearing=b["id"],
                drive=d["id"],
                journal_mm=dia,
                motor_rpm=rpm,
                stress_MPa=stress,
                bow_mm=bend,
                basic_L10_h=L10,
                budget=4 * b["price"] + 2 * d["price"],
                feasible=not rejected,
                rejected=" ".join(rejected),
            )
        )
    output(out, "alternatives.csv", history)
    options = sorted(
        (h for h in history if h["feasible"]), key=lambda q: (q["budget"], q["bow_mm"])
    )
    if not options:
        return dict(
            status="NO_FEASIBLE_OPTION", verification_failures=1, attempts=len(history), process=p
        )
    choice = options[0]
    b = next(r for r in catalog if r["id"] == choice["bearing"])
    # Independent equilibrium and beam integration using Castigliano's theorem.
    from scipy.integrate import quad

    J = math.pi * b["bore_mm"] ** 4 / 32
    displacement = 2 * quad(lambda x: F * (x / 2) ** 2 / (E * (J / 2)), 0, span / 2)[0]
    check(math.isclose(displacement, choice["bow_mm"], rel_tol=1e-9), "beam reference error")
    import cadquery as cq
    from cad import export
    from viewer import render

    def shaft(x, width, diameter, z):
        return cq.Solid.makeCylinder(diameter / 2, width, (x, 0, z), (1, 0, 0))

    shapes = {}
    explode = {}
    colors = {}
    for label, sign in (("Upper", 1), ("Lower", -1)):
        z = sign * (R + proc["exit_mm"] / 2)
        w = b["width_mm"]
        D = b["bore_mm"]
        roll = (
            shaft(-barrel / 2, barrel, 2 * R, z)
            .fuse(shaft(-(span + w) / 2, span + w, D, z))
            .clean()
        )
        shapes[label] = roll
        explode[label] = [0, 0, sign * R]
        colors[label] = "#297e87" if sign == 1 else "#456783"
        for suffix, side in [("Left", -1), ("Right", 1)]:
            x = side * span / 2 - w / 2
            name = label + suffix
            shapes[name] = shaft(x, w, b["outer_mm"], z).cut(shaft(x - 1, w + 2, D, z))
            explode[name] = [side * (w + R / 2), 0, sign * R]
            colors[name] = "#e19548"
    rgb = {
        key: tuple(int(value[j : j + 2], 16) / 255 for j in (1, 3, 5))
        for key, value in colors.items()
    }
    result = export(shapes, out, colors=rgb)
    actual = shapes["Upper"].distance(shapes["Lower"])
    check(
        abs(actual - proc["exit_mm"]) < 1e-5 and not result["interference_mm3"],
        "installed stand check failed",
    )
    render(shapes, out / "viewer.html", explode, colors)
    return dict(
        result,
        status="SCREENED",
        verification_failures=0,
        selected=choice,
        process=p,
        attempts=len(history),
        feasible_count=len(options),
        gap_mm=actual,
        design_force_N=F,
        design_torque_Nm=torque,
        currency=c["currency"],
        scope="Roll and bearing envelopes only. Symmetric static central load, uniform journal section beam surrogate, radial roller bearings. Nominal gap set to exit thickness. Budget covers four bearings and two drives only. Check shoulders, fatigue, stand compliance, fit, speed curve, thermal limits and supplier ratings separately.",
    )


if __name__ == "__main__":
    run(solve)
