"""Elastic fixed-free beam-column with signed root histories. Global X is the member axis."""

from collections import Counter
from itertools import chain, repeat
import math

from caseio import check, count, fields, run, scalar
from dfx_common import rows, txt
from solver_records import Evidence

CORNERS = {"YpZp": (1, 1), "YpZm": (1, -1), "YmZp": (-1, 1), "YmZm": (-1, -1)}
DIMENSIONS = ("length_mm", "width_mm", "depth_mm")


def bind(case, geometry):
    """Use global bounds only for filled axis-aligned boxes from the reopened STEP."""
    key = case.pop("occurrence")
    check(geometry and key in geometry["parts"], "member needs a generated occurrence")
    check(not set(DIMENSIONS).intersection(case), "do not override measured member dimensions")
    part = geometry["parts"][key]
    lo, hi = part["bounds_mm"]
    size = [scalar(scalar(b) - scalar(a), 0) for a, b in zip(lo, hi, strict=True)]
    check(
        len(size) == 3
        and part["face_types"] == {"PLANE": 6}
        and math.isclose(math.prod(size), scalar(part["volume_mm3"], 0), rel_tol=1e-9),
        "member requires an axis-aligned solid rectangular bar along X",
    )
    case.update(zip(DIMENSIONS, size, strict=True))
    return case


def metrics(c):
    keys = {
        "critical_N",
        "max_compression_N",
        "max_lateral_mm",
        "max_slope_rad",
        "peak_normal_MPa",
        "combined_bound_MPa",
        "buckling_ratio",
        "slope_ratio",
        "elastic_stress_ratio",
        "yield_ratio",
    }
    if "fatigue" in c:
        keys.update(("max_damage", "damage_ratio"))
    return keys


def ratio_check(key, value):
    # A buckling limit exactly at the elastic bifurcation is outside the solution domain.
    strict = key == "buckling_ratio"
    return dict(
        check=key,
        demand_ratio=scalar(value),
        op="<" if strict else "<=",
        limit=1,
        passed=value < 1 if strict else value <= 1,
    )


def validate_checks(c, r):
    """Rebuild the required gates from the solution domain and the request."""
    compression = max(0, -min(f[0] for f in c["history_N"]))
    critical = scalar(r["critical_N"], 0)
    ratios = {"buckling_ratio": c["factor"] * compression / critical}
    if compression or "fea" in c:
        ratios["elastic_range_ratio"] = critical / (r["area_mm2"] * c["proportional_MPa"])
    stable = compression < critical and ratios.get("elastic_range_ratio", 0) <= 1
    if stable:
        ratios.update(
            slope_ratio=r["max_slope_rad"] / c["max_slope_rad"],
            elastic_stress_ratio=r["combined_bound_MPa"] / c["proportional_MPa"],
            yield_ratio=c["factor"] * r["combined_bound_MPa"] / c["yield_MPa"],
        )
    elastic = stable and ratios["slope_ratio"] <= 1 and ratios["elastic_stress_ratio"] <= 1
    fatigue_status = "NOT_REQUESTED" if "fatigue" not in c else "BLOCKED"
    fea_status = "NOT_REQUESTED" if "fea" not in c else "BLOCKED"
    if elastic and "fatigue" in c:
        check(
            [s["corner"] for s in r["corners"]] == list(CORNERS)
            and max(s["damage"] for s in r["corners"]) == r["max_damage"],
            "inconsistent corner evidence",
        )
        ratios["damage_ratio"] = r["max_damage"] / c["fatigue"]["damage_limit"]
        fatigue_status = "PASSED" if ratios["damage_ratio"] <= 1 else "FAILED"
    if elastic and "fea" in c:
        levels = r["fea_levels"]
        check([v["elements"] for v in levels] == c["fea"]["elements"], "incomplete mesh evidence")
        for measure in ("error", "change"):
            tail = measure + "_ratio"
            ratios["fea_" + tail] = (
                max(levels[-1][k + tail] for k in ("tip_", "buckling_")) / c["fea"]["max_" + tail]
            )
        fea_status = (
            "AGREED"
            if max(ratios["fea_error_ratio"], ratios["fea_change_ratio"]) <= 1
            else "UNRESOLVED"
        )
    checks = [ratio_check(k, v) for k, v in ratios.items()]
    failed = [row["check"] for row in checks if not row["passed"]]
    check(
        r["checks"] == checks
        and all(v >= 0 and r[k] == v for k, v in ratios.items())
        and r["fatigue_status"] == fatigue_status
        and r["fea_status"] == fea_status
        and r["failed"] == failed
        and r["status"] == ("REVIEW_REQUIRED" if failed else "CHECKED"),
        "inconsistent member verdict",
    )


def validate(c):
    fields(
        c,
        "basis length_mm width_mm depth_mm E_MPa proportional_MPa yield_MPa factor Kt Kts max_slope_rad history_N",
        "fatigue fea",
    )
    txt(c["basis"])
    for k in (*DIMENSIONS, "E_MPa", "proportional_MPa", "yield_MPa"):
        scalar(c[k], 0)
    check(c["proportional_MPa"] <= c["yield_MPa"], "check proportional and yield strengths")
    check(
        min(scalar(c[k]) for k in ("factor", "Kt", "Kts")) >= 1,
        "invalid concentration or design factor",
    )
    check(scalar(c["max_slope_rad"], 0) <= 0.1, "small rotation limit must be at most 0.1 rad")
    states = rows(c["history_N"])
    check(len(states) <= 20000, "split long histories")
    for f in states:
        check(isinstance(f, list) and len(f) == 3, "each state needs signed Fx, Fy, Fz in N")
        for x in f:
            scalar(x)
    check(any(any(f) for f in states), "zero history")
    if "fatigue" in c:
        a = c["fatigue"]
        fields(a, "basis Kf ultimate_MPa repeats damage_limit curve_MPa_cycles", "below_curve")
        txt(a["basis"])
        n = count(a["repeats"], 1, 10**7)
        check(len(states) >= 3 and len(set(map(tuple, states))) > 1, "need a variable history")
        check(n == 1 or states[0] == states[-1], "close repeated histories in all force components")
        check((len(states) - 1) * n <= 2000000, "too many transitions for exact rainflow carryover")
        check(1 <= scalar(a["Kf"]) <= c["Kt"], "require 1 <= Kf <= Kt")
        check(scalar(a["ultimate_MPa"]) >= c["yield_MPa"], "ultimate below yield")
        check(scalar(a["damage_limit"], 0) <= 1, "damage limit must be in (0,1]")
        check(a.get("below_curve", "stop") in ("stop", "bound"), "unknown low amplitude policy")
        from structural import stress_curve

        stress_curve(a["curve_MPa_cycles"])
    if "fea" in c:
        import member_fea

        member_fea.validate(c["fea"])


def axis(force, compression, length, rigidity):
    """Exact small-slope solution for one plane with a fixed-direction axial dead load."""
    t = compression * length**2 / rigidity
    check(t < math.pi**2 / 4, "unstable elastic axis")
    if abs(t) < 1e-4:
        # Series avoid subtracting nearly equal quantities at zero axial force.
        displacement = 1 / 3 + t * (2 / 15 + t * (17 / 315 + t * 62 / 2835))
        slope = 1 / 2 + t * (5 / 24 + t * (61 / 720 + t * 1385 / 40320))
    else:
        theta = math.sqrt(abs(t))
        if t > 0:
            tangent = math.tan(theta)
            secant = 1 / math.cos(theta)
        else:
            tangent = math.tanh(theta)
            e = math.exp(-theta)
            secant = 2 * e / (1 + e * e)
        displacement = (tangent / theta - 1) / t
        slope = (secant - 1) / t
    tip = scalar(force * length**3 / rigidity * displacement)
    angle = scalar(force * length**2 / rigidity * slope)
    moment = scalar(force * length + compression * tip)
    # Internal transverse force is F + P v'(x). Its magnitude is largest at an end.
    shear = max(abs(force), abs(force + compression * angle))
    return tip, angle, moment, shear


def state(i, f, c, area, Iy, Iz):
    x, y, z = f
    length = c["length_mm"]
    uy, sy, mz, vy = axis(y, -x, length, c["E_MPa"] * Iz)
    uz, sz, minus_my, vz = axis(z, -x, length, c["E_MPa"] * Iy)
    axial = x / area
    by = mz * c["width_mm"] / (2 * Iz)
    bz = minus_my * c["depth_mm"] / (2 * Iy)
    corners = {k: scalar(axial - a * by - b * bz) for k, (a, b) in CORNERS.items()}
    normal = c["Kt"] * max(map(abs, corners.values()))
    tau = c["Kts"] * 1.5 * math.hypot(vy, vz) / area
    return dict(
        index=i,
        fx_N=x,
        fy_N=y,
        fz_N=z,
        tip_y_mm=uy,
        tip_z_mm=uz,
        lateral_mm=math.hypot(uy, uz),
        slope_rad=math.hypot(sy, sz),
        root_my_Nmm=-minus_my,
        root_mz_Nmm=mz,
        axial_MPa=axial,
        **{k + "_MPa": v for k, v in corners.items()},
        peak_normal_MPa=normal,
        shear_bound_MPa=tau,
        combined_bound_MPa=math.hypot(normal, math.sqrt(3) * tau),
    )


def fatigue(trace, corner, kt, spec, curve):
    """Count the whole finite record before grouping equal cycle ranges and means."""
    import rainflow
    from structural import stress_life

    series = chain(trace[:1], chain.from_iterable(repeat(trace[1:], spec["repeats"])))
    bins = Counter()
    first = {}
    for width, mean, num, i, j in rainflow.extract_cycles(series):
        if width:
            key = (width, mean)
            first.setdefault(key, (i, j))
            bins[key, num] += 1
    records = []
    for (width, mean), (i, j) in first.items():
        full, half = bins[(width, mean), 1], bins[(width, mean), 0.5]
        number = full + half / 2
        mean_local = kt * mean
        check(mean_local < spec["ultimate_MPa"], "mean stress outside Goodman model")
        amplitude = scalar(
            spec["Kf"] * width / 2 / (1 - max(0, mean_local) / spec["ultimate_MPa"]), 0
        )
        bound = amplitude < curve[0][0] and spec.get("below_curve") == "bound"
        life = curve[0][1] if bound else stress_life(curve, amplitude)
        records.append(
            dict(
                corner=corner,
                first_start=i,
                first_end=j,
                full_cycles=full,
                half_cycles=half,
                cycles=number,
                range_MPa=width,
                nominal_mean_MPa=mean,
                local_mean_MPa=mean_local,
                corrected_amplitude_MPa=amplitude,
                below_curve_bound=bound,
                life_cycles=life,
                damage=number / life,
            )
        )
    return records


def compute(c, evidence):
    validate(c)
    length, width, depth = (c[k] for k in DIMENSIONS)
    area = width * depth
    Iy, Iz = area * depth**2 / 12, area * width**2 / 12
    critical = scalar(math.pi**2 * c["E_MPa"] * min(Iy, Iz) / (2 * length) ** 2, 0)
    forces = c["history_N"]
    compression = max(0, -min(f[0] for f in forces))
    checks = []
    result = dict(
        area_mm2=area,
        Iy_mm4=Iy,
        Iz_mm4=Iz,
        critical_N=critical,
        max_compression_N=compression,
        fatigue_status="NOT_REQUESTED" if "fatigue" not in c else "BLOCKED",
        fea_status="NOT_REQUESTED" if "fea" not in c else "BLOCKED",
    )

    def gate(key, value):
        result[key] = scalar(value)
        checks.append(ratio_check(key, value))

    def finish():
        failures = [r["check"] for r in checks if not r["passed"]]
        if evidence:
            evidence.records("member_checks.csv", checks)
        return dict(
            result,
            checks=checks,
            verification_failures=len(failures),
            failed=failures,
            status="REVIEW_REQUIRED" if failures else "CHECKED",
            scope="Fixed-free prismatic rectangle, X axis, dead tip forces, small slopes. "
            "Combined elastic stress is a section bound. Fatigue covers signed root-corner normal stress only. "
            "No torsion, local instability, postbuckling, yielding or dynamic amplification.",
        )

    gate("buckling_ratio", c["factor"] * compression / critical)
    if compression or "fea" in c:
        gate("elastic_range_ratio", critical / (area * c["proportional_MPa"]))
        if compression >= critical or result["elastic_range_ratio"] > 1:
            return finish()
    if evidence is not None and "fea" in c:
        check(evidence.folder is not None, "FEA needs an evidence directory")
    states = [state(i, f, c, area, Iy, Iz) for i, f in enumerate(forces)]
    if evidence:
        evidence.records("member_states.csv", states)
    peak = max(states, key=lambda s: s["combined_bound_MPa"])
    travel = max(states, key=lambda s: s["lateral_mm"])
    result.update(
        peak_normal_MPa=max(s["peak_normal_MPa"] for s in states),
        combined_bound_MPa=peak["combined_bound_MPa"],
        stress_index=peak["index"],
        max_lateral_mm=travel["lateral_mm"],
        travel_index=travel["index"],
        max_slope_rad=max(s["slope_rad"] for s in states),
    )
    gate("slope_ratio", result["max_slope_rad"] / c["max_slope_rad"])
    gate("elastic_stress_ratio", result["combined_bound_MPa"] / c["proportional_MPa"])
    gate("yield_ratio", c["factor"] * result["combined_bound_MPa"] / c["yield_MPa"])
    if result["slope_ratio"] > 1 or result["elastic_stress_ratio"] > 1:
        return finish()
    if "fatigue" in c:
        from structural import stress_curve

        spec = c["fatigue"]
        curve = stress_curve(spec["curve_MPa_cycles"])
        sites = []
        cycles = []
        for corner in CORNERS:
            trace = [s[corner + "_MPa"] for s in states]
            rows_for_site = fatigue(trace, corner, c["Kt"], spec, curve)
            cycles.extend(rows_for_site)
            sites.append(
                dict(
                    corner=corner,
                    minimum_MPa=min(trace),
                    maximum_MPa=max(trace),
                    cycles=sum(r["cycles"] for r in rows_for_site),
                    damage=math.fsum(r["damage"] for r in rows_for_site),
                    bounded_cycles=sum(
                        r["cycles"] for r in rows_for_site if r["below_curve_bound"]
                    ),
                )
            )
        check(cycles, "no variable normal stress at any root corner")
        worst = max(sites, key=lambda s: s["damage"])
        result.update(corners=sites, damage_corner=worst["corner"], max_damage=worst["damage"])
        gate("damage_ratio", worst["damage"] / spec["damage_limit"])
        result["fatigue_status"] = "PASSED" if checks[-1]["passed"] else "FAILED"
        if evidence:
            evidence.records("corner_damage.csv", sites)
            evidence.records("member_cycles.csv", cycles)
    if "fea" in c:
        import member_fea

        check(evidence is not None, "FEA needs an evidence directory")
        fe = member_fea.compare(c, travel, critical, evidence)
        result.update(fe)
        for key in ("fea_error_ratio", "fea_change_ratio"):
            gate(key, fe[key])
    return finish()


def solve(c, out, base):
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
