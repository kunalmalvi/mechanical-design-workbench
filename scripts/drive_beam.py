"""One transverse influence line per isotropic shaft, plus its independent torque path."""

from math import hypot, fsum
from caseio import check, scalar
import rotor
from rotor_beam import reactions, response, bending_speed


def localize(spans, sites, seat, depth, label="HubRoot", major=0):
    """Use the inscribed core across keyed/splined seats. Keep the gross inertia mass."""
    left, right = seat
    sections = []
    locations = []
    for (a, b, d, dm), site in zip(spans, sites, strict=True):
        cuts = sorted({a, b, *[x for x in seat if a < x < b]})
        for start, end in zip(cuts, cuts[1:]):
            inside = left <= start and end <= right
            sections.append(
                (start, end, d - 2 * depth if inside else d, max(dm, major) if inside else dm)
            )
            locations.append((site[0], label, d - 2 * depth) if inside else site)
    return sections, locations


def prepare(s, connection, max_F, torques, rpm):
    """Axisymmetry makes the radial deflection magnitude independent of load direction."""
    z = s["plane"]
    base = s["base"]
    A, B = [b["z_mm"] for b in base["bearings"]]
    torque = max(map(abs, torques))
    loads = [
        dict(id="ExternalPort", z_mm=s["port"], fx_N=0, fy_N=0, torque_Nm=torque),
        dict(id="ToothPlane", z_mm=z, fx_N=max_F, fy_N=0, torque_Nm=-torque),
    ]
    c = dict(base, loads=loads, rpm=rpm)
    lands, ends, keys, forces, _ = rotor.validate(c)
    supports = reactions(forces, A, B)
    forces.extend((pos, x, y, 0.0) for pos, (x, y) in zip((A, B), supports, strict=True))
    spans, sites, inertia = rotor.partition(lands, ends, keys, forces)
    if connection["kind"] in ("key", "spline"):
        center = base["disks"][0]["z_mm"]
        half = s["profile"]["face_mm"] / 2
        depth = scalar(connection["shaft_depth_mm"], 0, s["profile"]["bore_mm"] / 2)
        k = scalar(connection["root_factor"])
        check(k >= 1 and "HubRoot" not in base["notches"], "invalid or duplicate root factor")
        c["notches"] = dict(base["notches"], HubRoot=dict(Kt=k, Kf=k, Kts=k))
        plan = s.get("plan")
        if plan:
            start = plan["z"] - s["origin"][2]
            major = 0
            if plan["n"] > 1:
                depth = 0
                major = 2 * hypot(plan["R"] + plan["h"], plan["w"] / 2)
            spans, sites = localize(
                spans, sites, (start, start + plan["length"]), depth, major=major
            )
            for label, pos in (("RingLeft", plan["near"]), ("RingRight", plan["far"])):
                check(label not in c["notches"], "reserved ring notch name")
                f = plan["ring"]["root_factor"]
                c["notches"][label] = dict(Kt=f, Kf=f, Kts=f)
                lo = pos - s["origin"][2]
                spans, sites = localize(
                    spans, sites, (lo, lo + plan["groove"]), plan["R"] - plan["gr"], label
                )
        else:
            spans, sites = localize(spans, sites, (center - half, center + half), depth)
        inertia = spans
    points = {}
    trace = response(spans, forces, A, B, c["E_MPa"], c["G_MPa"], stations=points)
    stress = rotor.strength(c, trace, sites)
    # Include a stop. All end torques vary together. Reversed bending is evaluated
    # at the greatest absolute torque. Use range and midpoint for signed torsion.
    low = min(0, *torques) / torque
    high = max(0, *torques) / torque
    for row in stress:
        mean = row["mean_equivalent_MPa"]
        alt = hypot(row["alternating_MPa"], mean * (high - low) / 2)
        steady = abs(mean * (high + low) / 2)
        row.update(
            combined_alternating_MPa=alt,
            cycle_mean_MPa=steady,
            cycle_ratio=c["factor"] * (alt / c["endurance_MPa"] + steady / c["ultimate_MPa"]),
        )
    disks = [(g["z_mm"], g["mass_kg"]) for g in c["disks"]]
    modes = [
        bending_speed(inertia, (A, B), disks, c["E_MPa"], c["density_kg_m3"], n) for n in (4, 8, 12)
    ]
    err = max(abs(x - y) for x, y in zip(modes, modes[1:]))
    check(err < modes[-1], "unstable drive shaft mode")
    twist = [row["twist_end_rad"] for row in trace] + [0.0]
    travel = max(row["peak_mm"] for row in trace)
    angle = max(twist) - min(twist)
    critical = rpm * c["critical_factor"] / modes[-1]
    check(points[z][0][0] >= 0, "negative driving point flexibility")
    summary = dict(
        shaft=s["shaft"],
        plane_mm=z,
        peak_normal_N=max_F,
        peak_torque_Nm=torque,
        max_rpm=rpm,
        max_deflection_mm=travel,
        max_twist_rad=angle,
        deflection_ratio=travel / c["max_deflection_mm"],
        twist_ratio=angle / c["max_twist_rad"],
        fatigue_ratio=max(r["cycle_ratio"] for r in stress),
        yield_ratio=max(r["yield_ratio"] for r in stress),
        mode4_rpm=modes[0],
        mode8_rpm=modes[1],
        first_critical_rpm=modes[-1],
        speed_allowance_rpm=err,
        critical_ratio=critical,
        critical_allowance=critical * err / (modes[-1] - err),
        refinement_ratio=abs(modes[-1] - modes[-2]) / modes[-1] / c["max_change_ratio"],
    )
    return dict(
        summary=summary,
        sections=stress,
        compliance=points[z][0][0] / max_F,
        max_moment=max(x["bending_Nmm"] for x in stress),
        slope=points[z][1][0] / max_F,
        reactions=[p[0] / max_F for p in supports],
        bearing_slopes=[points[x][1][0] / max_F for x in (A, B)],
    )


def life(bearing, shaft, limits, rows, base):
    """Basic L10 for a repeating block, weighted by actual revolutions."""
    exp = 3 if bearing["kind"] == "ball" else 10 / 3
    hours = fsum(r["hours"] for r in rows)
    turns = fsum(r["hours"] * abs(r["rpm"]) for r in rows)
    P = (fsum(r["hours"] * abs(r["rpm"]) * r["radial_N"] ** exp for r in rows) / turns) ** (1 / exp)
    n = turns / hours
    peak = max(rows, key=lambda r: r["radial_N"])
    slow = min(rows, key=lambda r: r["radial_N"])
    upper = max(abs(r["rpm"]) for r in rows)
    life = 1e6 / (60 * n) * (bearing["dynamic_N"] / scalar(P, 0)) ** exp
    return dict(
        shaft=shaft,
        bearing=bearing["id"],
        peak_block=peak["block"],
        equivalent_N=P,
        mean_rpm=n,
        max_N=peak["radial_N"],
        min_N=slow["radial_N"],
        min_load_ratio=limits[0] / slow["radial_N"],
        life_h=scalar(life, 0),
        life_ratio=base["min_life_h"] / life,
        static_ratio=base["min_static_factor"] * peak["radial_N"] / bearing["static_N"],
        speed_ratio=upper / bearing["limiting_rpm"],
        slope_ratio=max(r["slope_rad"] for r in rows) / limits[1],
    )
