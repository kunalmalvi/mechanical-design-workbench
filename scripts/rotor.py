"""Stepped rotating shaft under stationary radial forces and balanced steady torques."""

import math
import component
from caseio import check, fields, run, scalar
from dfx_common import rows, txt, unique
from engineering_math import name
from rotor_beam import bending_speed, reactions, response
from rotor_profile import describe, land, volume
from solver_records import Evidence

LIMITS = (
    "yield_ratio",
    "fatigue_ratio",
    "key_ratio",
    "deflection_ratio",
    "twist_ratio",
    "life_ratio",
    "bearing_static_ratio",
    "bearing_speed_ratio",
    "critical_ratio",
    "refinement_ratio",
)
METRICS = set(LIMITS) | {
    "shaft_mass_kg",
    "max_deflection_mm",
    "max_twist_rad",
    "min_life_h",
    "first_critical_rpm",
    "peak_bending_Nmm",
    "peak_torque_Nmm",
}


def validate(c):
    fields(
        c,
        "basis profile density_kg_m3 E_MPa G_MPa endurance_MPa yield_MPa ultimate_MPa factor rpm "
        "min_life_h min_static_factor critical_factor max_deflection_mm max_twist_rad "
        "max_change_ratio bearings loads notches",
        "disks",
    )
    txt(c["basis"])
    for k in (
        "density_kg_m3",
        "E_MPa",
        "G_MPa",
        "endurance_MPa",
        "yield_MPa",
        "ultimate_MPa",
        "rpm",
        "min_life_h",
        "max_deflection_mm",
        "max_twist_rad",
    ):
        scalar(c[k], 0)
    check(c["endurance_MPa"] <= c["yield_MPa"] <= c["ultimate_MPa"], "inconsistent shaft strengths")
    check(c["E_MPa"] < 3 * c["G_MPa"], "inconsistent isotropic moduli")
    check(
        min(scalar(c[k]) for k in ("factor", "min_static_factor")) >= 1, "design factors below one"
    )
    scalar(c["critical_factor"], 1)
    scalar(c["max_change_ratio"], 0, 1)
    lands, ends, keys = describe(c["profile"])
    details = c["notches"]
    check(
        isinstance(details, dict) and set(details) == {s["id"] for s in ends + keys},
        "supply factors for exactly the fillets and keyways present",
    )
    for s in ends + keys:
        spec = details[s["id"]]
        key_fields = " shear_limit_MPa contact_limit_MPa hub_contact_mm" if s in keys else ""
        fields(spec, "basis Kt Kf Kts" + key_fields)
        txt(spec["basis"])
        check(
            scalar(spec["Kt"]) >= scalar(spec["Kf"]) >= 1 and scalar(spec["Kts"]) >= 1,
            "invalid bending or torsional concentration",
        )
        for k in key_fields.split():
            scalar(spec[k], 0)
    seen = set()
    seats = rows(c["bearings"])
    check(len(seats) == 2, "require two radial bearings")
    last = None
    for s in seats:
        fields(s, "id basis z_mm width_mm bore_mm kind dynamic_N static_N limiting_rpm")
        name(unique(s["id"], seen))
        txt(s["basis"])
        check(s["kind"] in ("ball", "roller"), "invalid bearing kind")
        for k in ("width_mm", "bore_mm", "dynamic_N", "static_N", "limiting_rpm"):
            scalar(s[k], 0)
        z = scalar(s["z_mm"], 0)
        a, b = z - s["width_mm"] / 2, z + s["width_mm"] / 2
        check(land(lands, a, b)["d"] == s["bore_mm"], "bearing bore and shaft seat differ")
        check(last is None or a >= last, "overlapping or unordered bearings")
        check(all(k["b"] < a or k["a"] > b for k in keys), "bearing crosses a keyway")
        last = b
    disks = c.get("disks", [])
    end = lands[-1]["end"]
    check(isinstance(disks, list) and len(disks) <= 32, "invalid disk list")
    for item in disks:
        fields(item, "id z_mm mass_kg")
        name(unique(item["id"], seen))
        check(0 <= scalar(item["z_mm"]) <= end, "disk outside shaft")
        scalar(item["mass_kg"], 0)
    forces = []
    transfers = {}
    check(len(rows(c["loads"])) <= 64, "split complex load models")
    for item in c["loads"]:
        fields(item, "id z_mm fx_N fy_N torque_Nm", "keyway")
        name(unique(item["id"], seen))
        z = scalar(item["z_mm"])
        check(0 <= z <= end, "load outside shaft")
        t = scalar(item["torque_Nm"]) * 1000
        forces.append((z, scalar(item["fx_N"]), scalar(item["fy_N"]), t))
        seat = next((k for k in keys if k["a"] <= z <= k["b"]), None)
        if "keyway" in item or (seat and t):
            check(
                seat
                and seat["id"] == item.get("keyway")
                and t != 0
                and seat["id"] not in transfers
                and seat["a"] + seat["w"] / 2 <= z <= seat["b"] - seat["w"] / 2,
                "keyed torque needs one matching transfer on the straight flank",
            )
            transfers[seat["id"]] = abs(t)
    check(len(transfers) == len(keys), "every keyway needs a torque transfer")
    scale = math.fsum(abs(f[3]) for f in forces)
    check(abs(math.fsum(f[3] for f in forces)) <= 1e-12 * scale, "unbalanced shaft torque")
    return lands, ends, keys, forces, transfers


def seat_ratings(c, forces, A, B):
    supports = []
    for s, (x, y) in zip(c["bearings"], reactions(forces, A, B), strict=True):
        p = scalar(math.hypot(x, y))
        check(p > 0, "unloaded bearing, check support layout and minimum radial load")
        exp = 3 if s["kind"] == "ball" else 10 / 3
        life = scalar(1e6 / (60 * c["rpm"]) * (s["dynamic_N"] / p) ** exp, 0)
        supports.append(
            dict(
                id=s["id"],
                z_mm=s["z_mm"],
                fx_N=x,
                fy_N=y,
                radial_N=p,
                life_h=life,
                life_ratio=c["min_life_h"] / life,
                bearing_static_ratio=c["min_static_factor"] * p / s["static_N"],
                bearing_speed_ratio=c["rpm"] / s["limiting_rpm"],
            )
        )
    return supports


def key_rating(k, s, torque, factor):
    # Straight-sided contact only. Use the minimum contact radius and wall height.
    length = k["b"] - k["a"] - k["w"]
    height = min(s["hub_contact_mm"], math.sqrt((k["d"] / 2) ** 2 - (k["w"] / 2) ** 2) - k["x"])
    force = torque / k["x"]
    shear = force / (length * k["w"])
    contact = force / (length * height)
    sh = factor * shear / s["shear_limit_MPa"]
    cr = factor * contact / s["contact_limit_MPa"]
    return dict(
        id=k["id"],
        transfer_Nmm=torque,
        force_N=force,
        effective_length_mm=length,
        contact_height_mm=height,
        shear_MPa=shear,
        contact_MPa=contact,
        shear_ratio=sh,
        contact_ratio=cr,
        key_ratio=max(sh, cr),
    )


def partition(lands, ends, keys, forces):
    points = sorted(
        {v for s in lands for v in (s["start"], s["end"])}
        | {v for k in ends + keys for v in (k["a"], k["b"])}
        | {f[0] for f in forces}
    )
    spans = []
    sites = []
    inertia = []
    for a, b in zip(points, points[1:]):
        s = next(v for v in lands if v["start"] <= a < b <= v["end"])
        n = next((k for k in ends + keys if k["a"] <= a < b <= k["b"]), {})
        d = s["d"]
        core = d - 2 * n.get("h", 0)
        dm = d + 2 * n.get("r", 0)
        spans.append((a, b, core, dm))
        sites.append((s["id"], n.get("id"), d))
        if inertia and inertia[-1][2:] == (core, dm):
            inertia[-1] = (inertia[-1][0], b, core, dm)
        else:
            inertia.append(spans[-1])
    check(len(inertia) <= 64, "too many inertia intervals")
    return spans, sites, inertia


def strength(c, trace, sites):
    """Both sides of every breakpoint. Moment norm is convex on each interval."""
    values = []
    for r, (section, site, d) in zip(trace, sites, strict=True):
        factors = c["notches"].get(site, {"Kt": 1, "Kf": 1, "Kts": 1})
        factors = {k: factors[k] for k in ("Kt", "Kts", "Kf")}
        for end in ("start", "end"):
            m = math.hypot(r[end + "_mx_Nmm"], r[end + "_my_Nmm"])
            t = r["torque_Nmm"]
            material = {k: c[k] for k in ("endurance_MPa", "yield_MPa", "ultimate_MPa", "factor")}
            if m or t:
                result, _ = component.shaft(
                    dict(
                        kind="rotating_shaft",
                        basis=c["basis"],
                        diameter_mm=d,
                        bending_Nmm=m,
                        torque_Nmm=t,
                        **material,
                        **factors,
                    )
                )
            else:
                result = dict(
                    alternating_MPa=0.0,
                    mean_equivalent_MPa=0.0,
                    peak_MPa=0.0,
                    fatigue_ratio=0.0,
                    yield_ratio=0.0,
                )
            values.append(
                dict(
                    section=section,
                    notch=site or "",
                    z_mm=r[end + "_mm"],
                    side="right" if end == "start" else "left",
                    diameter_mm=d,
                    bending_Nmm=m,
                    torque_Nmm=t,
                    **factors,
                    **result,
                )
            )
    return values


def ratios(c, r):
    a, b = r["refinement"][-2:]
    return dict(
        yield_ratio=r["yield_site"]["yield_ratio"],
        fatigue_ratio=r["fatigue_site"]["fatigue_ratio"],
        key_ratio=max((s["key_ratio"] for s in r["keys"]), default=0),
        deflection_ratio=r["max_deflection_mm"] / c["max_deflection_mm"],
        twist_ratio=r["max_twist_rad"] / c["max_twist_rad"],
        life_ratio=c["min_life_h"] / r["min_life_h"],
        bearing_static_ratio=max(v["bearing_static_ratio"] for v in r["bearings"]),
        bearing_speed_ratio=max(v["bearing_speed_ratio"] for v in r["bearings"]),
        critical_ratio=c["critical_factor"] * c["rpm"] / r["first_critical_rpm"],
        refinement_ratio=abs(a["rpm"] - b["rpm"]) / b["rpm"] / c["max_change_ratio"],
    )


def validate_checks(c, r):
    check(
        len(r["bearings"]) == 2
        and len(r["keys"]) == len(c["profile"].get("keyways", []))
        and [v["order"] for v in r["refinement"]] == [4, 8, 12]
        and r["refinement"][-1]["rpm"] == r["first_critical_rpm"]
        and min(v["life_h"] for v in r["bearings"]) == r["min_life_h"],
        "incomplete rotor evidence",
    )
    expected = ratios(c, r)
    check(
        all(scalar(r[k]) == v and v >= 0 for k, v in expected.items()), "inconsistent rotor ratios"
    )
    failures = [k for k in LIMITS if expected[k] > 1]
    check(
        r["failed"] == failures and r["status"] == ("REVIEW_REQUIRED" if failures else "CHECKED"),
        "inconsistent rotor decision",
    )


def compute(c, evidence):
    lands, ends, keys, forces, transfers = validate(c)
    A, B = [s["z_mm"] for s in c["bearings"]]
    seats = seat_ratings(c, forces, A, B)
    forces.extend((s["z_mm"], s["fx_N"], s["fy_N"], 0.0) for s in seats)
    spans, sites, inertia = partition(lands, ends, keys, forces)
    trace = response(spans, forces, A, B, c["E_MPa"], c["G_MPa"])
    stress = strength(c, trace, sites)
    twist = [r["twist_end_rad"] for r in trace] + [0.0]
    keys = [key_rating(k, c["notches"][k["id"]], transfers[k["id"]], c["factor"]) for k in keys]
    disks = [(m["z_mm"], m["mass_kg"]) for m in c.get("disks", [])]
    modes = []
    for n in (4, 8, 12):
        speed = bending_speed(inertia, (A, B), disks, c["E_MPa"], c["density_kg_m3"], n)
        modes.append(
            dict(
                order=n,
                inertia_points=n * len(inertia) + len(disks),
                rpm=speed,
                change_ratio=abs(modes[-1]["rpm"] - speed) / speed if modes else None,
            )
        )
    r = dict(
        shaft_mass_kg=volume(c["profile"]) * c["density_kg_m3"] * 1e-9,
        min_life_h=min(s["life_h"] for s in seats),
        bearings=seats,
        keys=keys,
        peak_bending_Nmm=max(s["bending_Nmm"] for s in stress),
        peak_torque_Nmm=max(abs(s["torque_Nmm"]) for s in stress),
        max_deflection_mm=max(r["peak_mm"] for r in trace),
        deflection_at_mm=max(trace, key=lambda s: s["peak_mm"])["peak_at_mm"],
        max_twist_rad=max(twist) - min(twist),
        first_critical_rpm=speed,
        refinement=modes,
        yield_site=max(stress, key=lambda s: s["yield_ratio"]),
        fatigue_site=max(stress, key=lambda s: s["fatigue_ratio"]),
        scope="Stationary radial forces, steady torque, solid circular sections. Reversed bending, "
        "steady torsion, nominal stress factors, basic radial bearing life. First synchronous "
        "bending estimate only. No gyroscopic, support compliance, local contact or spectrum analysis.",
    )
    r.update(ratios(c, r))
    error = max(abs(u["rpm"] - v["rpm"]) for u, v in zip(modes, modes[1:]))
    allowances = {"first_critical_rpm": error}
    check(error < speed, "first bending estimate is unstable, review inertia discretization")
    if error:
        allowances["critical_ratio"] = r["critical_ratio"] * error / (speed - error)
    failures = [k for k in LIMITS if scalar(r[k]) > 1]
    r.update(
        failed=failures,
        verification_failures=len(failures),
        numerical_allowances=allowances,
        status="REVIEW_REQUIRED" if failures else "CHECKED",
    )
    if evidence:
        for file, records in [
            ("rotor_spans", trace),
            ("rotor_sections", stress),
            ("rotor_keys", keys),
            ("rotor_bearings", seats),
            ("rotor_speed", modes),
        ]:
            if records:
                evidence.records(file + ".csv", records)
    return r


def summary(r):
    """A compact decision record for agents. Preserve both physical sides of a step."""
    worst = max(LIMITS, key=r.get)
    bearing = min(r["bearings"], key=lambda b: b["life_h"])
    return dict(
        governing=worst,
        utilization=r[worst],
        fatigue_site=r["fatigue_site"],
        yield_site=r["yield_site"],
        bearing=bearing["id"],
        min_life_h=r["min_life_h"],
        shaft_mass_kg=r["shaft_mass_kg"],
        first_critical_rpm=r["first_critical_rpm"],
        speed_allowance_rpm=r["numerical_allowances"]["first_critical_rpm"],
        max_deflection_mm=r["max_deflection_mm"],
        deflection_at_mm=r["deflection_at_mm"],
        max_twist_rad=r["max_twist_rad"],
        key_ratio=r["key_ratio"],
    )


def solve(c, out, base):
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
