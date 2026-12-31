"""CalculiX verification cases, signed stress history fatigue screening and offline VTK inspection."""

import math, re, shutil, subprocess
from caseio import run, fields, check, count, scalar, sha
from dfx_common import output, txt, rows


def stress_curve(data):
    curve = [(scalar(x, 0), scalar(y, 0)) for x, y in rows(data)]
    check(
        len(curve) > 1 and all(x < b and y > d for (x, y), (b, d) in zip(curve, curve[1:])),
        "sort by increasing amplitude, decreasing cycles",
    )
    return curve


def stress_life(curve, a):
    for (x, y), (u, v) in zip(curve, curve[1:]):
        if x <= a <= u:
            return y * (v / y) ** (math.log(a / x) / math.log(u / x))
    raise ValueError(f"amplitude {a} MPa outside S-N evidence")


def solve(c, out, base):
    """Select column, coupon, fatigue or field. Each model has a separate evidence boundary."""
    mode = c["model"]
    if mode == "field":
        import pyvista as pv
        import numpy as np

        fields(c, "model file field association")
        src = base / c["file"]
        check(src.suffix.lower() == ".vtk", "single legacy VTK file required")
        grid = pv.read(src)
        assoc = c["association"]
        check(assoc in ("cell", "point"), "specify cell or point")
        data = grid.cell_data if assoc == "cell" else grid.point_data
        key = txt(c["field"])
        vals = np.asarray(data[key])
        if vals.ndim == 2:
            vals = np.linalg.norm(vals, axis=1)
        check(
            vals.ndim == 1 and np.all(np.isfinite(vals)) and np.all(np.isfinite(grid.points)),
            "invalid field",
        )
        xyz = grid.cell_centers().points if assoc == "cell" else grid.points
        check(len(vals) == len(xyz) > 0, "field length mismatch")
        return dict(
            field=key,
            association=assoc,
            minimum=float(vals.min()),
            maximum=float(vals.max()),
            peak_xyz=xyz[vals.argmax()],
            cells=grid.n_cells,
            points=grid.n_points,
            scope="Vector magnitudes or scalar values. Coordinates use file units. Cell positions are centers.",
        )
    if mode == "fatigue":
        import rainflow

        fields(c, "model stress_MPa curve_MPa_cycles ultimate_MPa repeats basis")
        txt(c["basis"])
        s = list(map(scalar, rows(c["stress_MPa"])))
        check(len(s) >= 3 and max(s) > min(s), "require a variable signed stress history")
        rep = count(c["repeats"], 1, 10**7)
        limit = scalar(c["ultimate_MPa"], 0)
        check(
            max(s) < limit and (rep == 1 or s[0] == s[-1]),
            "check tensile limit and repeated block closure",
        )
        curve = stress_curve(c["curve_MPa_cycles"])
        check(
            (len(s) - 1) * rep <= 2000000,
            "split long histories using a validated cycle carryover scheme",
        )
        trace = s[:1] + s[1:] * rep
        cycles = []
        for width, mean, number, i, j in rainflow.extract_cycles(trace):
            if width == 0:
                continue
            amplitude = width / 2 / (1 - max(mean, 0) / limit)
            N = stress_life(curve, amplitude)
            cycles.append(
                dict(
                    start=i,
                    end=j,
                    count=number,
                    range_MPa=width,
                    mean_MPa=mean,
                    corrected_amplitude_MPa=amplitude,
                    life_cycles=N,
                    damage=number / N,
                )
            )
        output(out, "cycles.csv", cycles)
        return dict(
            damage=math.fsum(v["damage"] for v in cycles),
            cycles=sum(v["count"] for v in cycles),
            scope="Uniaxial rainflow, tensile Goodman correction only, log-log interpolation, linear Miner sum. No extrapolation, strain-life or multiaxial claim.",
        )
    check(mode in ("column", "coupon"), "unsupported structural case")
    E = scalar(c["E_MPa"], 0)
    nu = scalar(c["nu"], -1, 0.499)
    L = scalar(c["length_mm"], 0)
    if mode == "column":
        fields(c, "model length_mm E_MPa nu width_mm depth_mm elements")
        w = scalar(c["width_mm"], 0)
        d = scalar(c["depth_mm"], 0)
        n = count(c["elements"], 5, 500)
        lines = ["*NODE"] + [f"{i + 1},{L * i / (2 * n):.11g},0.,0." for i in range(2 * n + 1)]
        lines += ["*ELEMENT,TYPE=B32,ELSET=BEAMS"] + [
            f"{i + 1},{2 * i + 1},{2 * i + 2},{2 * i + 3}" for i in range(n)
        ]
        lines += [
            "*MATERIAL,NAME=MAT",
            "*ELASTIC",
            f"{E},{nu}",
            "*BEAM SECTION,ELSET=BEAMS,MATERIAL=MAT,SECTION=RECT",
            f"{w},{d}",
            "0.,1.,0.",
            "*BOUNDARY",
            "1,1,6",
            "*STEP",
            "*BUCKLE",
            "2,0.001",
            "*CLOAD",
            f"{2 * n + 1},1,-1.",
            "*NODE FILE",
            "U",
            "*END STEP",
        ]
    else:
        fields(c, "model length_mm E_MPa nu strain plastic_curve")
        strain = scalar(c["strain"], 0, 1)
        curve = [(scalar(a, 0), scalar(b)) for a, b in rows(c["plastic_curve"])]
        check(
            len(curve) > 1
            and curve[0][1] == 0
            and all(x <= u and y < v for (x, y), (u, v) in zip(curve, curve[1:])),
            "need true stress versus plastic strain starting at zero",
        )
        check(strain <= curve[-1][1] + curve[-1][0] / E, "insufficient hardening curve")
        lines = ["*NODE"] + [
            f"{i + 1},{L * x},{y},{z}"
            for i, (x, y, z) in enumerate(
                [
                    (0, 0, 0),
                    (1, 0, 0),
                    (1, 1, 0),
                    (0, 1, 0),
                    (0, 0, 1),
                    (1, 0, 1),
                    (1, 1, 1),
                    (0, 1, 1),
                ]
            )
        ]
        lines += [
            "*ELEMENT,TYPE=C3D8,ELSET=BODY",
            "1,1,2,3,4,5,6,7,8",
            "*NSET,NSET=XMIN",
            "1,4,5,8",
            "*NSET,NSET=XMAX",
            "2,3,6,7",
            "*NSET,NSET=YMIN",
            "1,2,5,6",
            "*NSET,NSET=ZMIN",
            "1,2,3,4",
            "*MATERIAL,NAME=MAT",
            "*ELASTIC",
            f"{E},{nu}",
            "*PLASTIC",
        ]
        lines += [f"{a},{b}" for a, b in curve]
        lines += [
            "*SOLID SECTION,ELSET=BODY,MATERIAL=MAT",
            "*BOUNDARY",
            "XMIN,1,1",
            "YMIN,2,2",
            "ZMIN,3,3",
            "*STEP,NLGEOM",
            "*STATIC",
            "0.05,1.,0.00001,0.1",
            "*BOUNDARY",
            f"XMAX,1,1,{L * strain:.11g}",
            "*NODE FILE",
            "U,RF",
            "*EL FILE",
            "S,PEEQ",
            "*NODE PRINT,NSET=XMAX,TOTALS=ONLY",
            "RF",
            "*EL PRINT,ELSET=BODY",
            "PEEQ",
            "*END STEP",
        ]
    (out / "model.inp").write_text("\n".join(lines) + "\n")
    ccx = shutil.which("ccx")
    check(ccx, "CalculiX ccx required")
    with (out / "solver.log").open("w") as log:
        p = subprocess.run(
            [ccx, "model"], cwd=out, stdout=log, stderr=subprocess.STDOUT, timeout=300
        )
    log = (out / "solver.log").read_text(errors="replace")
    check(p.returncode == 0 and "Job finished" in log and "*ERROR" not in log, "inspect solver.log")
    data = (out / "model.dat").read_text()
    result = dict(model=mode, solver_sha256=sha(ccx), warning_count=log.count("*WARNING"))
    if mode == "column":
        factors = [float(v) for v in re.findall(r"(?m)^\s*\d+\s+([-+.0-9Ee]+)\s*$", data)]
        check(len(factors) >= 2 and min(factors) > 0, "missing positive buckling factors")
        ref = math.pi**2 * E * (w * d * min(w, d) ** 2 / 12) / (2 * L) ** 2
        return dict(
            result,
            critical_N=min(factors),
            euler_N=ref,
            relative_error=abs(min(factors) / ref - 1),
            scope="Fixed-free straight column, unit compression, first eigenvalue. No imperfection or nonlinear collapse allowance.",
        )
    forces = re.findall(r"total force .*?time\s+(\S+)\s+(\S+)", data)
    check(forces and math.isclose(float(forces[-1][0]), 1), "incomplete prescribed strain")
    curve_rows = [dict(strain=float(t) * strain, nominal_MPa=float(f)) for t, f in forces]
    output(out, "coupon.csv", curve_rows)
    pe = [float(v) for v in re.findall(r"(?m)^\s*1\s+\d+\s+([-+.0-9Ee]+)\s*$", data)]
    check(pe, "no PEEQ output")
    return dict(
        result,
        nominal_MPa=curve_rows[-1]["nominal_MPa"],
        peak_plastic_strain=max(pe),
        scope="Single-element uniaxial coupon with 1 mm² initial area and isotropic hardening. Material-law verification only.",
    )


if __name__ == "__main__":
    run(solve)
