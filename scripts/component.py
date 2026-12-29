"""Nominal mechanical component screens. All capacities and factors are project inputs."""

import math
from caseio import fields, check, scalar, run
from dfx_common import nn, output, txt


def shaft(c):
    fields(
        c,
        "kind basis diameter_mm bending_Nmm torque_Nmm Kt Kf Kts endurance_MPa yield_MPa ultimate_MPa factor",
    )
    d = scalar(c["diameter_mm"], 0)
    b = 32 * nn(c["bending_Nmm"]) / (math.pi * d**3)
    t = 16 * abs(scalar(c["torque_Nmm"])) / (math.pi * d**3)
    kt, kf, ks = [scalar(c[k]) for k in ("Kt", "Kf", "Kts")]
    se, sy, su = [scalar(c[k], 0) for k in ("endurance_MPa", "yield_MPa", "ultimate_MPa")]
    check(
        kt >= kf >= 1 and ks >= 1 and se <= sy <= su and b + t > 0,
        "check stress concentration, strength and loading basis",
    )
    alt = kf * b
    mean = math.sqrt(3) * ks * t
    peak = math.hypot(kt * b, mean)
    return dict(
        alternating_MPa=alt,
        mean_equivalent_MPa=mean,
        peak_MPa=peak,
        fatigue_ratio=c["factor"] * (alt / se + mean / su),
        yield_ratio=c["factor"] * peak / sy,
    ), (
        "Rotating solid circular section. Fully reversed bending and steady torsion. Modified Goodman and peak elastic yield. Supply corrected endurance and notch factors. No transient spectrum."
    )


def spring(c):
    fields(
        c,
        "kind basis wire_mm mean_diameter_mm active_turns G_MPa free_mm solid_mm reserve_mm force_N allowable_MPa factor",
    )
    d, D, n, g, l, h, f, allow = [
        scalar(c[k], 0)
        for k in "wire_mm mean_diameter_mm active_turns G_MPa free_mm solid_mm force_N allowable_MPa".split()
    ]
    reserve = nn(c["reserve_mm"])
    index = D / d
    check(
        index > 1 and n >= 1 and n * d <= h < l and l > h + reserve,
        "check coil dimensions, turns, solid height and reserve",
    )
    k = g * d**4 / (8 * D**3 * n)
    wahl = (4 * index - 1) / (4 * index - 4) + 0.615 / index
    stress = wahl * 8 * f * D / (math.pi * d**3)
    travel = f / k
    return dict(
        spring_index=index,
        rate_N_mm=k,
        deflection_mm=travel,
        loaded_mm=l - travel,
        remaining_mm=l - travel - h - reserve,
        shear_MPa=stress,
        stress_ratio=c["factor"] * stress / allow,
        travel_ratio=travel / (l - h - reserve),
    ), (
        "Guided round-wire close-coiled compression spring. Linear rate, Wahl shear correction and supplied solid height. Check winding limits, seating, surge and fatigue separately."
    )


def column(c):
    fields(
        c,
        "kind basis E_MPa area_mm2 inertia_mm4 length_mm effective_factor compression_N proportional_MPa factor",
    )
    E, A, I, L, K, F, prop = [
        scalar(c[k], 0)
        for k in "E_MPa area_mm2 inertia_mm4 length_mm effective_factor compression_N proportional_MPa".split()
    ]
    critical = math.pi**2 * E * I / (K * L) ** 2
    return dict(
        slenderness=K * L / math.sqrt(I / A),
        critical_N=critical,
        elastic_range_ratio=critical / (A * prop),
        buckling_ratio=c["factor"] * F / critical,
    ), (
        "Straight uniform elastic column, centric loading, least supported axis. A critical stress above the proportional limit needs an inelastic model. Check eccentricity and local modes separately."
    )


def wear(c):
    fields(c, "kind basis coefficient normal_N sliding_m hardness_MPa area_mm2 allowance_mm factor")
    k, F, s, h, A, allow = [
        scalar(c[key], 0)
        for key in "coefficient normal_N sliding_m hardness_MPa area_mm2 allowance_mm".split()
    ]
    v = k * F * s * 1000 / h
    return dict(volume_mm3=v, average_depth_mm=v / A, wear_ratio=c["factor"] * v / A / allow), (
        "Archard sliding wear, dimensionless coefficient, constant load and hardness, uniform wear area. Use test data for the actual pair, environment and lubrication."
    )


def weld(c):
    fields(c, "kind basis leg_mm effective_length_mm shear_N allowable_MPa factor")
    a, L, f, limit = [
        scalar(c[k], 0) for k in "leg_mm effective_length_mm shear_N allowable_MPa".split()
    ]
    t = a / math.sqrt(2)
    stress = f / (t * L)
    return dict(throat_mm=t, shear_MPa=stress, stress_ratio=c["factor"] * stress / limit), (
        "Equal-leg 90 degree fillet, direct uniform shear through the effective throat. No eccentricity, combined loading, fatigue, weld quality or code qualification."
    )


MODELS = {
    "rotating_shaft": shaft,
    "compression_spring": spring,
    "elastic_column": column,
    "sliding_wear": wear,
    "fillet_weld": weld,
}


def solve(c, out, base):
    check(c["kind"] in MODELS, "unsupported component")
    txt(c["basis"])
    check(scalar(c["factor"]) >= 1, "factor must be at least one")
    values, scope = MODELS[c["kind"]](c)
    for v in values.values():
        scalar(v)
    checks = [
        dict(check=k, demand_ratio=v, limit=1, passed=v <= 1)
        for k, v in values.items()
        if k.endswith("_ratio")
    ]
    failed = [r["check"] for r in checks if not r["passed"]]
    if out is not None:
        output(out, "capacity.csv", checks)
    return dict(
        **values,
        checks=checks,
        governing_ratio=max(r["demand_ratio"] for r in checks),
        failed=failed,
        verification_failures=len(failed),
        status="REVIEW_REQUIRED" if failed else "CHECKED",
        scope=scope,
    )


if __name__ == "__main__":
    run(solve)
