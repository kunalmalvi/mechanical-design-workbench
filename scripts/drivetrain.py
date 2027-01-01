"""One external spur stage and two supported elastic shafts, coupled by the common normal."""

from cmath import rect
from math import atan2, cos, sin, sqrt, hypot, isclose, fsum
from caseio import check, fields, run, scalar
from dfx_common import rows, txt, unique, nn
from engineering_math import name
from solver_records import Evidence
import drive_beam, drive_joint, drive_model, spur

TABLES = (
    "masses",
    "shafts",
    "sections",
    "load_path",
    "mesh",
    "bearings",
    "reactions",
    "connections",
    "limits",
)
METRICS = {
    "unit_cost",
    "mass_kg",
    "min_life_h",
    "max_alignment_mm",
    "max_backlash_mm",
    "min_backlash_mm",
    "min_contact_ratio",
    "max_contact_MPa",
    "max_bending_MPa",
    "max_deflection_mm",
    "max_twist_rad",
    "max_center_change_mm",
    "peak_normal_N",
    "max_reaction_N",
    "connection_ratio",
    "governing_ratio",
}
HINTS = {
    "alignment": "Move the mesh toward midspan, shorten the span or increase shaft stiffness.",
    "backlash": "Review the complete centre stack and thinning range with the displaced axes.",
    "shaft": "Check the critical section, support spacing, torque range and operating speeds.",
    "bearing": "Compare the seat reactions and slopes with the catalogue across all duty blocks.",
    "connection": "Compare both fit extremes, effective engagement, torque and retention demand.",
    "mesh": "Recheck tooth counts, face width, pressure limits and both centre extremes.",
}


def loaded_center(a, B, angle, normal, direction, beams, width):
    """Closed form follower load on two round shafts. B is the sum of the base radii."""
    movement = normal * fsum(b["compliance"] for b in beams)
    slope = normal * fsum(b["slope"] for b in beams)
    span = sqrt((a - B) * (a + B)) + movement
    center = hypot(B, span)
    pressure = atan2(span, B)
    rotation = atan2(direction * movement * cos(pressure), center - movement * sin(pressure))
    radial = rect(1, angle + rotation)
    unit = radial * complex(sin(pressure), direction * cos(pressure))
    delta = rect(a, angle) + movement * unit
    check(abs(delta - center * radial) < 1e-8, "loaded centre equilibrium mismatch")
    # Rigid tilt across the common face. Find both extrema of the norm of a line segment.
    edge = abs(slope) * width / 2
    nearest = max(-edge, min(edge, -span))
    return dict(
        force=normal * unit,
        center=center,
        rotation=rotation,
        low=hypot(B, span + nearest),
        high=hypot(B, span + edge),
        tilt=2 * edge,
        radial=normal * sin(pressure),
        tangential=direction * normal * cos(pressure),
    )


def validate(c):
    fields(
        c,
        "basis mesh input output duty initial_alignment_mm max_alignment_mm costing model",
        "measured",
    )
    txt(c["basis"])
    nn(c["initial_alignment_mm"])
    scalar(c["max_alignment_mm"], 0)
    check(type(c.get("measured", False)) is bool, "invalid installation flag")
    seen = set()
    check(len(rows(c["duty"])) <= 48, "split long duty histories")
    for row in c["duty"]:
        fields(row, "id torque_Nm rpm hours")
        name(unique(row["id"], seen))
        scalar(row["hours"], 0)
        check(
            scalar(row["rpm"]) * scalar(row["torque_Nm"]) > 0,
            "nonzero motoring blocks need matching signed torque and speed",
        )


def finish(r, evidence):
    limits = r["limits"]
    failed = [x for x in limits if not x["passed"]]
    r["failed"] = [x["site"] + "." + x["check"] for x in failed]
    r["guidance"] = list(dict.fromkeys(HINTS[x["group"]] for x in failed))
    numeric = [x for x in limits if x["ratio"] is not None]
    blocked = [x for x in failed if x["ratio"] is None]
    if blocked:
        r["governing"] = blocked[0]
    elif numeric:
        r["governing"] = max(numeric, key=lambda x: x["ratio"])
        r["governing_ratio"] = r["governing"]["ratio"]
    r.update(status="REVIEW_REQUIRED" if failed else "CHECKED", verification_failures=len(failed))
    for k in METRICS.intersection(r):
        scalar(r[k])
    if evidence:
        for key in TABLES:
            if r[key]:
                evidence.records("drive_" + key + ".csv", r[key])
    return r


def compute(c, evidence=None):
    validate(c)
    sides, pair, angle, masses, _ = drive_model.components(c)
    r = dict(
        mounted=c.get("measured", False),
        **{k: [] for k in TABLES},
        scope="Parallel unshifted external pair. Ideal radial supports, rigid gear faces, linear shaft bending and steady signed duty blocks. "
        "Bearing envelopes. Detailed positive seats require explicit assembly couplings. No housing flexibility, motor transients, shock, lubrication or operating authorization.",
    )
    r["masses"] = masses
    r.update(drive_model.estimate(c["costing"], masses))

    def limit(group, site, key, ratio=None):
        if ratio is not None:
            scalar(ratio)
            check(ratio >= 0, "negative utilization")
        r["limits"].append(
            dict(
                group=group,
                site=site,
                check=key,
                ratio=ratio,
                passed=ratio is not None and ratio <= 1,
            )
        )

    def gear_checks(site, g):
        for k in g["failed"]:
            if not k.endswith((".bending_ratio", ".surface_ratio")):
                limit("backlash" if "backlash" in k else "mesh", site, k)
        for quantity, reason in (
            ("min_contact_ratio", "contact_continuity"),
            ("min_clearance_mm", "root_clearance"),
            ("min_backlash_mm", "tight_backlash"),
            ("max_backlash_mm", "loose_backlash"),
            ("min_land_mm", "tip_land"),
            ("min_rim_mm", "rim"),
        ):
            if g.get(quantity, 0) > 0 and not any(f.endswith(reason) for f in g["failed"]):
                value = (
                    g[quantity] / pair[quantity]
                    if quantity.startswith("max")
                    else pair[quantity] / g[quantity]
                )
                limit("backlash" if "backlash" in quantity else "mesh", site, quantity, value)
        if g["ratings"]:
            for k in ("surface_ratio", "bending_ratio"):
                limit("mesh", site, k, g[k])

    duty = c["duty"]
    peak = max(duty, key=lambda row: abs(row["torque_Nm"]))
    spec = dict(pair, input_Nm=abs(peak["torque_Nm"]), input_rpm=abs(peak["rpm"]))
    initial = spur.compute(spec)
    gear_checks("unloaded_centres", initial)
    if not initial["ratings"]:
        return finish(r, evidence)
    ratio = initial["speed_ratio"]
    B = sum(g["base_mm"] for g in initial["geometry"])
    K = pair["load_factor"]
    peak_F = initial["normal_N"] * K
    r["peak_normal_N"] = peak_F
    r["gear_ratio"] = ratio
    beams = []
    connections = []
    for i, s in enumerate(sides):
        base = s["base"]
        key = s["shaft"]
        connection = s["connection"]
        if s["plan"]:
            p = s["plan"]
            limit("connection", key, "flank_lash", p["lash_deg"] / p["max_lash_deg"])
            limit("connection", key, "endplay", p["endplay_mm"] / p["max_float_mm"])
            limit(
                "connection",
                key,
                "machined_rim",
                max(p["min_rim_mm"], pair["min_rim_mm"]) / p["rim_mm"],
            )
        if s["thermal_fit"]:
            t = s["thermal_fit"]
            if (
                t["hot_min_mm"] < t["allowed_min_mm"] - 1e-9
                or t["hot_max_mm"] > t["allowed_max_mm"] + 1e-9
            ):
                limit("connection", key, "thermal_fit")
            if connection["kind"] == "interference":
                if (
                    -t["hot_max_mm"] < connection["min_interference_mm"] - 1e-9
                    or -t["hot_min_mm"] > connection["max_interference_mm"] + 1e-9
                ):
                    limit("connection", key, "pressure_range")
            elif t["hot_min_mm"] < -1e-9:
                limit("connection", key, "pilot_interference")
        mat = spec[("pinion", "wheel")[i] + "_material"]
        E, G = base["E_MPa"], base["G_MPa"]
        joint = dict(
            connection=connection,
            diameter_mm=s["profile"]["bore_mm"],
            hub_outer_mm=2 * s["root"],
            length_mm=s["profile"]["face_mm"],
            shaft_E_MPa=E,
            shaft_nu=E / (2 * G) - 1,
            hub_E_MPa=mat["E_MPa"],
            hub_nu=mat["nu"],
        )
        connections.append(joint)
        torques = [K * row["torque_Nm"] * (ratio if i else 1) for row in duty]
        rpm = max(abs(row["rpm"]) for row in duty) / (ratio if i else 1)
        b = drive_beam.prepare(s, connection, peak_F, torques, rpm)
        beams.append(b)
        r["shafts"].append(b["summary"])
        r["sections"].extend(dict(shaft=key, **v) for v in b["sections"])
        for k in (
            "deflection_ratio",
            "twist_ratio",
            "fatigue_ratio",
            "yield_ratio",
            "critical_ratio",
            "refinement_ratio",
        ):
            limit("shaft", key, k, b["summary"][k])

    r["max_deflection_mm"] = max(x["max_deflection_mm"] for x in r["shafts"])
    r["max_twist_rad"] = max(x["max_twist_rad"] for x in r["shafts"])
    all_meshes = [initial]
    for row in duty:
        block = row["id"]
        T = row["torque_Nm"]
        direction = 1 if T > 0 else -1
        F = peak_F * abs(T) / spec["input_Nm"]
        for i, s in enumerate(sides):
            shaft = s["shaft"]
            torque = K * T * (ratio if i else 1)
            joint = dict(connections[i], torque_Nm=torque, radial_N=F)
            if joint["connection"]["kind"] == "interference":
                joint.update(
                    eccentricity_mm=abs(s["plane"] - s["base"]["disks"][0]["z_mm"]),
                    bending_Nmm=beams[i]["max_moment"] * F / peak_F,
                )
            p = s["plan"]
            result = drive_joint.rating(joint, integral=bool(p and p["n"] > 1))
            if s["thermal_fit"]:
                result.update(s["thermal_fit"])
            if p:
                result.update(
                    coupling=p["id"],
                    lash_deg=p["lash_deg"],
                    rim_mm=p["rim_mm"],
                    endplay_mm=p["endplay_mm"],
                )
            r["connections"].append(dict(shaft=shaft, block=block, **result))
            limit(
                "connection", block + "." + shaft, result["governing"], result["connection_ratio"]
            )
        for station in initial["mesh"]:
            label = station["station"]
            a = station["center_mm"]
            state = loaded_center(a, B, angle, F, direction, beams, initial["overlap_mm"])
            low, high = state["low"], state["high"]
            # Free rolling into the working flank. Installed phase was checked before loading.
            updated = dict(
                spec,
                input_Nm=abs(T),
                input_rpm=abs(row["rpm"]),
                center_mm=(low + high) / 2,
                center_tolerance_mm=(high - low) / 2,
            )
            updated.pop("phase_rad")
            loaded = spur.compute(updated)
            all_meshes.append(loaded)
            site = block + "." + label
            gear_checks(site, loaded)
            alignment = state["tilt"] + c["initial_alignment_mm"]
            limit("alignment", site, "face", alignment / c["max_alignment_mm"])
            peak_point = loaded.get("governing_contact", {})
            r["mesh"].append(
                dict(
                    block=block,
                    station=label,
                    free_mm=a,
                    loaded_mm=state["center"],
                    change_mm=state["center"] - a,
                    rotation_rad=state["rotation"],
                    alignment_mm=alignment,
                    face_min_mm=low,
                    face_max_mm=high,
                    min_backlash_mm=loaded.get("min_backlash_mm"),
                    max_backlash_mm=loaded.get("max_backlash_mm"),
                    contact_ratio=loaded.get("min_contact_ratio"),
                    max_contact_MPa=loaded.get("max_contact_MPa"),
                    max_bending_MPa=loaded.get("max_bending_MPa"),
                    contact_point=peak_point.get("point", "blocked"),
                    normal_N=F,
                    radial_N=state["radial"],
                    tangential_N=state["tangential"],
                    failed=" ".join(loaded["failed"]),
                )
            )
            for i, (s, b) in enumerate(zip(sides, beams, strict=True)):
                shaft = s["shaft"]
                force = state["force"] * (1 if i else -1)
                port = K * T * (ratio if i else 1)
                speed = row["rpm"] / (-ratio if i else 1)
                radius = state["center"] * (ratio if i else 1) / (1 + ratio)
                check(
                    isclose(radius * state["tangential"], port * 1000, rel_tol=1e-10),
                    "torque and pitch radius disagree",
                )
                r["load_path"].append(
                    dict(
                        block=block,
                        station=label,
                        shaft=shaft,
                        rpm=speed,
                        plane_mm=s["plane"],
                        port_mm=s["port"],
                        fx_N=force.real,
                        fy_N=force.imag,
                        port_Nm=port,
                        mesh_Nm=-port,
                        dx_mm=b["compliance"] * force.real,
                        dy_mm=b["compliance"] * force.imag,
                        slope_x_rad=b["slope"] * force.real,
                        slope_y_rad=b["slope"] * force.imag,
                    )
                )
                residual = force
                moment = force * s["plane"]
                for j, seat in enumerate(s["base"]["bearings"]):
                    reaction = force * b["reactions"][j]
                    residual += reaction
                    moment += reaction * seat["z_mm"]
                    r["reactions"].append(
                        dict(
                            block=block,
                            station=label,
                            shaft=shaft,
                            bearing=seat["id"],
                            hours=row["hours"],
                            rpm=speed,
                            z_mm=seat["z_mm"],
                            fx_N=reaction.real,
                            fy_N=reaction.imag,
                            global_x_mm=s["origin"][0],
                            global_y_mm=s["origin"][1],
                            global_z_mm=seat["z_mm"] + s["origin"][2],
                            housing_fx_N=-reaction.real,
                            housing_fy_N=-reaction.imag,
                            radial_N=abs(reaction),
                            slope_rad=abs(b["bearing_slopes"][j]) * F,
                        )
                    )
                check(
                    abs(residual) < 1e-8 * F and abs(moment) < 1e-8 * F * max(s["plane"], 1),
                    "bearing equilibrium failed",
                )
    for s in sides:
        for seat, limits in zip(s["base"]["bearings"], s["limits"], strict=True):
            # Normal force magnitude is constant across centre conditions. Count each block once.
            bearing = seat["id"]
            samples = [
                x for x in r["reactions"] if x["bearing"] == bearing and x["station"] == "nominal"
            ]
            record = drive_beam.life(seat, s["shaft"], limits, samples, s["base"])
            r["bearings"].append(record)
            for k in ("min_load_ratio", "life_ratio", "static_ratio", "speed_ratio", "slope_ratio"):
                limit("bearing", bearing, k, record[k])
    r["min_life_h"] = min(x["life_h"] for x in r["bearings"])
    r["max_reaction_N"] = max(x["max_N"] for x in r["bearings"])
    r["max_center_change_mm"] = max(x["change_mm"] for x in r["mesh"])
    r["max_alignment_mm"] = max(x["alignment_mm"] for x in r["mesh"])
    if all(v["connection_ratio"] is not None for v in r["connections"]):
        r["connection_ratio"] = max(v["connection_ratio"] for v in r["connections"])
    for key, op in (
        ("max_contact_MPa", max),
        ("max_bending_MPa", max),
        ("min_contact_ratio", min),
        ("min_backlash_mm", min),
        ("max_backlash_mm", max),
    ):
        if all(key in x for x in all_meshes):
            r[key] = op(x[key] for x in all_meshes)
    return finish(r, evidence)


def summary(r):
    return dict(
        mounted=r["mounted"],
        governing=r["governing"],
        currency=r["currency"],
        bearings=r["bearings"],
        shafts=r["shafts"],
        gear_ratio=r["gear_ratio"],
        **{k: r[k] for k in sorted(METRICS)},
    )


def validate_checks(c, r):
    from runcheck import exact

    check(exact(compute(c), r), "inconsistent coupled drive evidence")


def solve(c, out, base):
    """Resolve a complete numeric assembly, duty, supports and connections."""
    if "measured" in c:
        from pathlib import Path
        from caseio import load
        from runcheck import verify_interfaces

        check(base and c["measured"] is True, "use a resolved model for standalone work")
        cad = load(Path(base) / "output.json")
        verify_interfaces(Path(base), c["model"], cad)
        drive_model.bind(c, cad)
    return compute(c, Evidence(out) if out is not None else None)


if __name__ == "__main__":
    run(solve)
