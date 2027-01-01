"""External spur pair. Exact reference geometry, bounded backlash, Lewis and Hertz screens."""

from math import acos, cos, degrees, pi, radians, sin, sqrt, tan
from caseio import check, fields, run, scalar
from dfx_common import txt, nn
from gear_profile import describe
from solver_records import Evidence

SIDES = ("pinion", "wheel")
METRICS = {
    "speed_ratio",
    "error_ratio",
    "output_rpm",
    "center_mm",
    "overlap_mm",
    "min_backlash_mm",
    "max_backlash_mm",
    "min_side_gap_mm",
    "min_contact_ratio",
    "min_clearance_mm",
    "min_active_margin_mm",
    "min_land_mm",
    "min_rim_mm",
    "normal_N",
    "max_tangential_N",
    "max_radial_N",
    "max_contact_MPa",
    "max_bending_MPa",
    "surface_ratio",
    "bending_ratio",
}


def validate(c):
    fields(
        c,
        "pinion wheel center_mm axial_offset_mm basis input_Nm input_rpm target_ratio "
        "max_error_ratio center_tolerance_mm thickness_tolerance_mm min_backlash_mm max_backlash_mm "
        "min_land_mm min_rim_mm min_clearance_mm min_contact_ratio load_factor pinion_material wheel_material",
        "phase_rad",
    )
    txt(c["basis"])
    for key in (
        "center_mm",
        "input_Nm",
        "input_rpm",
        "target_ratio",
        "min_backlash_mm",
        "min_land_mm",
        "min_rim_mm",
        "min_clearance_mm",
    ):
        scalar(c[key], 0)
    scalar(c["min_contact_ratio"], 1)
    scalar(c["max_backlash_mm"], c["min_backlash_mm"])
    check(
        nn(c["max_error_ratio"]) < 1 and scalar(c["load_factor"]) >= 1,
        "invalid ratio band or load factor",
    )
    check(nn(c["center_tolerance_mm"]) < c["center_mm"], "centre interval includes zero")
    nn(c["thickness_tolerance_mm"])
    scalar(c["axial_offset_mm"])
    check(abs(scalar(c.get("phase_rad", 0))) <= pi, "invalid mesh phase")
    for side in SIDES:
        mat = c[side + "_material"]
        fields(mat, "basis E_MPa nu lewis_factor bending_limit_MPa contact_limit_MPa")
        txt(mat["basis"])
        scalar(mat["nu"], -1, 0.5)
        scalar(mat["lewis_factor"], 0, 1)
        for k in ("E_MPa", "bending_limit_MPa", "contact_limit_MPa"):
            scalar(mat[k], 0)
    gears = [describe(c[s]) for s in SIDES]
    check(
        all(c["pinion"][k] == c["wheel"][k] for k in ("module_mm", "pressure_deg")),
        "common module and reference pressure angle required",
    )
    return gears


def mesh(c, gears, a, label):
    """Common tangent coordinates measured from the two base tangency points."""
    p, w = gears
    alpha = radians(c["pinion"]["pressure_deg"])
    bases = p["base_mm"] + w["base_mm"]
    ref = p["pitch_mm"] + w["pitch_mm"]
    span = sqrt((a - bases) * (a + bases))
    angle = acos(bases / a)
    thin = c["pinion"]["thin_mm"] + c["wheel"]["thin_mm"]
    nominal = a * (thin / ref + 2 * (span / bases - angle - (tan(alpha) - alpha)))
    shift = 2 * c["thickness_tolerance_mm"] * a / ref
    phase = abs(c.get("phase_rad", 0)) * a / (p["teeth"] + w["teeth"])
    u, v = [g["base_mm"] * g["end_roll"] for g in gears]
    roll = span / bases
    return dict(
        station=label,
        center_mm=a,
        angle_deg=degrees(angle),
        nominal_backlash_mm=nominal,
        min_backlash_mm=nominal - shift,
        max_backlash_mm=nominal + shift,
        phase_offset_mm=phase,
        min_side_gap_mm=(nominal - shift) / 2 - phase,
        contact_ratio=(u + v - span) / (pi * c["pinion"]["module_mm"] * cos(alpha)),
        clearance_mm=min(a - p["tip_mm"] - w["root_mm"], a - w["tip_mm"] - p["root_mm"]),
        blend_margin_mm=min(
            a - p["tip_mm"] - w["blend_end_mm"], a - w["tip_mm"] - p["blend_end_mm"]
        ),
        pinion_margin_mm=span - v - p["base_mm"] * p["start_roll"],
        wheel_margin_mm=span - u - w["base_mm"] * w["start_roll"],
        pitch_margin_mm=min(g["base_mm"] * (g["end_roll"] - roll) for g in gears),
        span_mm=span,
        pinion_roll_mm=p["base_mm"] * roll,
        wheel_roll_mm=w["base_mm"] * roll,
        tangential_N=1000 * c["input_Nm"] * ref / (a * p["pitch_mm"]),
        radial_N=1000 * c["input_Nm"] * sin(angle) / p["base_mm"],
    )


def strength(c, gears, r):
    p, w = gears
    # For fixed base pitch the normal load is constant. Worst full-load Hertz stress
    # is at an endpoint since u*(span-u) is concave on the active line.
    normal = r["normal_N"]
    factor = c["load_factor"]
    width = r["overlap_mm"]
    load = factor * max(r["max_tangential_N"], 1000 * c["input_Nm"] / p["pitch_mm"])
    modulus = 1 / sum(
        (1 - c[s + "_material"]["nu"] ** 2) / c[s + "_material"]["E_MPa"] for s in SIDES
    )
    trace = []
    for row in r["mesh"]:
        span = row["span_mm"]
        for point, u in (
            ("approach", span - w["base_mm"] * w["end_roll"]),
            ("pitch", row["pinion_roll_mm"]),
            ("recess", p["base_mm"] * p["end_roll"]),
        ):
            v = span - u
            reduced = scalar(u * v / span, 0)
            pressure = sqrt(factor * normal * modulus / (pi * width * reduced))
            trace.append(
                dict(
                    station=row["station"],
                    point=point,
                    pinion_radius_mm=u,
                    wheel_radius_mm=v,
                    reduced_radius_mm=reduced,
                    pressure_MPa=scalar(pressure, 0),
                )
            )
    peak = max(trace, key=lambda row: row["pressure_MPa"])
    ratings = []
    for s in SIDES:
        mat = c[s + "_material"]
        bending = load / (width * c[s]["module_mm"] * mat["lewis_factor"])
        ratings.append(
            dict(
                member=s,
                bending_MPa=scalar(bending, 0),
                bending_limit_MPa=mat["bending_limit_MPa"],
                bending_ratio=bending / mat["bending_limit_MPa"],
                contact_limit_MPa=mat["contact_limit_MPa"],
                surface_ratio=peak["pressure_MPa"] / mat["contact_limit_MPa"],
            )
        )
    r.update(
        contact=trace,
        governing_contact=peak,
        ratings=ratings,
        max_contact_MPa=peak["pressure_MPa"],
        max_bending_MPa=max(row["bending_MPa"] for row in ratings),
        surface_ratio=max(row["surface_ratio"] for row in ratings),
        bending_ratio=max(row["bending_ratio"] for row in ratings),
    )
    for row in ratings:
        for key in ("bending_ratio", "surface_ratio"):
            if scalar(row[key], 0) > 1:
                r["failed"].append(row["member"] + "." + key)


def compute(c, evidence=None):
    gears = validate(c)
    p, w = gears
    ratio = w["teeth"] / p["teeth"]
    a = c["center_mm"]
    tol = c["center_tolerance_mm"]
    dt = c["thickness_tolerance_mm"]
    offset = c["axial_offset_mm"]
    width = min(p["face_mm"], offset + w["face_mm"]) - max(0, offset)
    failures = []

    def require(condition, label):
        if not condition:
            failures.append(label)

    geometry = []
    for s, g in zip(SIDES, gears, strict=True):
        alpha = radians(c[s]["pressure_deg"])
        land = g["land_mm"] - dt * g["tip_mm"] / g["pitch_mm"]
        gap = pi / g["teeth"] - g["root_angle_rad"] - dt / (2 * g["pitch_mm"])
        undercut = g["teeth"] * sin(alpha) ** 2 / 2
        geometry.append(
            dict(member=s, **g, min_land_mm=land, root_gap_rad=gap, undercut_ratio=undercut)
        )
        require(undercut >= 1, s + ".rack_undercut")
        require(land >= c["min_land_mm"], s + ".tip_land")
        require(gap > 0, s + ".root_blend")
        require(g["rim_mm"] >= c["min_rim_mm"], s + ".rim")
    r = dict(
        geometry=geometry,
        speed_ratio=ratio,
        error_ratio=abs(ratio - c["target_ratio"]) / c["target_ratio"],
        output_rpm=-c["input_rpm"] / ratio,
        center_mm=a,
        overlap_mm=max(0, width),
        failed=failures,
        min_land_mm=min(g["min_land_mm"] for g in geometry),
        min_rim_mm=min(g["rim_mm"] for g in gears),
        mesh=[],
        ratings=[],
        contact=[],
        mounted="phase_rad" in c,
        scope="Rigid, unshifted external spur pair. Symmetric centre and pitch thickness bounds. "
        "Static full-load line contact and module Lewis screening. No cutter, life, dynamic or standards rating.",
    )
    require(r["error_ratio"] <= c["max_error_ratio"], "ratio_error")
    require(width > 0, "no_face_overlap")
    if a - tol <= p["base_mm"] + w["base_mm"]:
        failures.append("no_common_tangent")
    else:
        rows = [
            mesh(c, gears, a + d, k) for d, k in ((-tol, "tight"), (0, "nominal"), (tol, "loose"))
        ]
        lo, _, hi = rows
        r.update(
            mesh=rows,
            min_backlash_mm=lo["min_backlash_mm"],
            max_backlash_mm=hi["max_backlash_mm"],
            min_side_gap_mm=lo["min_side_gap_mm"],
            min_contact_ratio=hi["contact_ratio"],
            min_clearance_mm=lo["clearance_mm"],
            min_active_margin_mm=min(lo["pinion_margin_mm"], lo["wheel_margin_mm"]),
            normal_N=1000 * c["input_Nm"] / p["base_mm"],
            max_tangential_N=lo["tangential_N"],
            max_radial_N=hi["radial_N"],
        )
        require(lo["min_backlash_mm"] >= c["min_backlash_mm"], "tight_backlash")
        require(hi["max_backlash_mm"] <= c["max_backlash_mm"], "loose_backlash")
        require(lo["min_side_gap_mm"] > 0, "phase_or_binding")
        require(hi["contact_ratio"] >= c["min_contact_ratio"], "contact_continuity")
        require(lo["clearance_mm"] >= c["min_clearance_mm"], "root_clearance")
        require(lo["blend_margin_mm"] > 0, "tip_blend_envelope")
        require(r["min_active_margin_mm"] > 0, "involute_interference")
        require(hi["pitch_margin_mm"] > 0, "pitch_outside_flank")
        # Do not assign stresses to a pair with invalid contact geometry.
        if all(f in ("ratio_error", "loose_backlash", "tight_backlash") for f in failures):
            strength(c, gears, r)
    for key in METRICS.intersection(r):
        scalar(r[key])
    r.update(
        verification_failures=len(failures), status="REVIEW_REQUIRED" if failures else "CHECKED"
    )
    if evidence:
        for file in ("geometry", "mesh", "contact", "ratings"):
            if r[file]:
                evidence.records("gear_" + file + ".csv", r[file])
    return r


def validate_checks(c, r):
    from runcheck import exact

    check(exact(compute(c), r), "inconsistent gear decision or evidence")


def summary(r):
    return dict(
        mounted=r["mounted"],
        teeth=[g["teeth"] for g in r["geometry"]],
        governing_contact=r["governing_contact"],
        ratings=r["ratings"],
        **{k: r[k] for k in sorted(METRICS)},
    )


def solve(c, out, base):
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
