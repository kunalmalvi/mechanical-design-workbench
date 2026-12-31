"""Frictionless contact patch in CalculiX and an independent axial preloaded joint calculation."""

import re, shutil, subprocess
from caseio import check, fields, scalar, run, sha
from dfx_common import output, txt


def contact(c, out):
    keys = "width_mm depth_mm height_mm E_MPa penalty_N_mm3 gap_mm travel_mm max_error_ratio"
    fields(c, "model " + keys)
    w, d, h, E, k, g, t, tol = [scalar(c[key], 0) for key in keys.split()]
    check(
        g < t and (t - g) / (2 * h) < 0.005 and tol < 0.1,
        "require contact within the small-strain reference range",
    )
    exe = shutil.which("ccx")
    check(exe, "CalculiX ccx required")
    nodes = [
        (x, y, z) for z in (0, h, h + g, 2 * h + g) for x, y in ((0, 0), (w, 0), (w, d), (0, d))
    ]
    deck = out / "patch.inp"
    lines = "\n".join(f"{i},{x:.10g},{y:.10g},{z:.10g}" for i, (x, y, z) in enumerate(nodes, 1))
    deck.write_text(f"""*HEADING
Axial closure with separable penalty contact
*NODE
{lines}
*ELEMENT,TYPE=C3D8,ELSET=ALL
1,1,2,3,4,5,6,7,8
2,9,10,11,12,13,14,15,16
*MATERIAL,NAME=MAT
*ELASTIC
{E:.10g},0.
*SOLID SECTION,ELSET=ALL,MATERIAL=MAT
*NSET,NSET=BASE
1,2,3,4
*NSET,NSET=TOP
13,14,15,16
*NSET,NSET=ALLN,GENERATE
1,16,1
*SURFACE,NAME=LOW
1,S2
*SURFACE,NAME=HIGH
2,S1
*SURFACE INTERACTION,NAME=CON
*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR
{k:.10g}
*CONTACT PAIR,INTERACTION=CON,TYPE=SURFACE TO SURFACE
HIGH,LOW
*BOUNDARY
ALLN,1,2
BASE,3,3
*STEP,NLGEOM,INC=200
*STATIC
0.1,1.,1.e-8,0.1
*BOUNDARY
TOP,3,3,-{t:.10g}
*NODE PRINT,NSET=BASE,TOTALS=ONLY
RF
*NODE PRINT,NSET=TOP,TOTALS=ONLY
RF
*END STEP
""")
    with (out / "solver.log").open("w") as log:
        p = subprocess.run(
            [exe, "-i", "patch"], cwd=out, stdout=log, stderr=subprocess.STDOUT, timeout=120
        )
    text = (out / "solver.log").read_text(errors="replace")
    check(
        p.returncode == 0 and "Job finished" in text and "*ERROR" not in text,
        "contact calculation failed",
    )
    data = (out / "patch.dat").read_text()
    forces = {}
    for key, time, x, y, z in re.findall(
        r"total force .*? for set (BASE|TOP) and time\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", data
    ):
        forces.setdefault(scalar(float(time)), {})[key] = scalar(float(z))
    history = []
    for f, values in sorted(forces.items()):
        check(set(values) == {"TOP", "BASE"}, "incomplete reactions")
        F = values["BASE"]
        ref = w * d * max(t * f - g, 0) / (2 * h / E + 1 / k)
        history.append(
            dict(
                travel_mm=t * f,
                force_N=F,
                opposing_N=values["TOP"],
                reference_N=ref,
                imbalance_N=abs(F + values["TOP"]),
            )
        )
    check(history and abs(max(forces) - 1) < 1e-7, "incomplete solution")
    output(out, "contact.csv", history)
    ref = history[-1]["reference_N"]
    error = max(abs(r["force_N"] - r["reference_N"]) for r in history) / ref
    balance = max(r["imbalance_N"] for r in history) / ref
    return dict(
        force_N=history[-1]["force_N"],
        reference_N=ref,
        max_error_ratio=error,
        imbalance_ratio=balance,
        verification_failures=int(error > tol or balance > 1e-5),
        binary_sha256=sha(exe),
        scope="Two C3D8 blocks, zero Poisson ratio, axial displacement control. Error normalized by final reference force. No friction or thread geometry.",
    )


def load_fraction(kb, km):
    """Elastic fraction of separating load taken by a centered bolt."""
    kb, km = scalar(kb, 0), scalar(km, 0)
    fraction = kb / (kb + km)
    return scalar(fraction, 0, 1)


def preload(c, evidence):
    keys = "bolt_stiffness_N_mm member_stiffness_N_mm proof_MPa tensile_area_mm2 max_load_N"
    fields(c, "model preload_range_N basis " + keys)
    txt(c["basis"])
    kb, km, proof, A, load = [scalar(c[v], 0) for v in keys.split()]
    lo, hi = [scalar(v, 0) for v in c["preload_range_N"]]
    check(lo <= hi, "preload range order")
    C = load_fraction(kb, km)
    sep = lo / (1 - C)
    table = []
    for label, initial in (("low", lo), ("high", hi)):
        for force in sorted({0, load, min(load, initial / (1 - C))}):
            clamp = max(0, initial - (1 - C) * force)
            bolt = force + clamp
            table.append(
                dict(case=label, external_N=force, bolt_N=bolt, clamp_N=clamp, stress_MPa=bolt / A)
            )
    evidence.records("joint.csv", table)
    stress = max(a["stress_MPa"] for a in table)
    return dict(
        load_fraction=C,
        separation_N=sep,
        minimum_clamp_N=max(0, lo - (1 - C) * load),
        peak_MPa=stress,
        proof_margin_ratio=proof / stress,
        verification_failures=int(load >= sep) + int(stress >= proof),
        scope="Centered axial load per bolt. Linear stiffness before separation. No prying, thread, thermal, shear, torque-scatter or fatigue assessment.",
    )


def solve(c, out, base):
    from solver_records import Evidence

    if c["model"] == "contact":
        return contact(c, out)
    check(c["model"] == "preload", "expected contact or preload")
    return preload(c, Evidence(out))


if __name__ == "__main__":
    run(solve)
