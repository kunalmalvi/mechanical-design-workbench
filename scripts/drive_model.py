"""Resolve the same occurrence tree before and after the CAD kernel measures each seat."""

from math import atan2, dist, isclose, fsum
from caseio import check, fields, scalar
from dfx_common import rows, unique, txt, nn
from engineering_math import name
import gear_profile, rotor_profile, couplings

SIDES = ("input", "output")


def expand(a, study):
    """Make assembly and reused screen inputs visible to dependency and challenge tracking."""
    if a["solver"] != "drivetrain":
        return a
    spec = a["case"]
    if "from_screen" in spec:
        fields(spec, "from_screen")
        matches = [
            x
            for x in study["screen"]["analyses"]
            if x["id"] == spec["from_screen"] and x["solver"] == "drivetrain"
        ]
        check(len(matches) == 1, "require one drivetrain screen")
        spec = matches[0]["case"]
    check(
        "model" not in spec and "measured" not in spec,
        "assembly and measurement overrides prohibited",
    )
    return dict(a, case=dict(spec, model=study["assembly"]))


def links(c):
    screens = []
    installed = []
    for phase in ("screen", "validation"):
        for a in c.get(phase, {}).get("analyses", []):
            if a["solver"] != "drivetrain":
                continue
            check("assembly" in c, "drivetrain needs an assembly")
            if phase == "screen":
                check("from_screen" not in a["case"], "screen defines the duty")
                screens.append(a["id"])
            else:
                fields(a["case"], "from_screen")
                installed.append(a["case"]["from_screen"])
    check(
        len(set(screens)) == len(screens) and sorted(screens) == sorted(installed),
        "pair each drivetrain screen with one installed validation",
    )


def components(c):
    model = c["model"]
    _, plans = couplings.expand(model)
    specs = {}
    seen = set()
    for part in rows(model["definitions"]):
        specs[name(unique(part["id"], seen))] = part
    occurrences = {}
    seen = set()
    for o in rows(model["occurrences"]):
        occurrences[name(unique(o["id"], seen))] = o
    assigned = set()

    def get(key, shape):
        check(key in occurrences and key not in assigned, "missing or shared drive component")
        assigned.add(key)
        o = occurrences[key]
        part = specs[o["part"]]
        features = rows(part["features"])
        check(
            len(features) == 1 and features[0]["shape"] == shape, "expected one complete " + shape
        )
        rot = o.get("rotate_deg", [0, 0, 0])
        check(
            rot[:2] == [0, 0] and len(rot) == 3 and (shape == "spur" or rot[2] == 0),
            "parallel +Z axes required",
        )
        at = o.get("at_mm", [0, 0, 0])
        check(len(at) == 3, "XYZ position required")
        return part, features[0], [scalar(v) for v in at], scalar(rot[2])

    gears = {}
    supports = []
    fits = []
    masses = []
    for tag in SIDES:
        side = c[tag]
        fields(side, "shaft gear port rotor bearings connection")
        check(side["port"] in ("start", "end"), "torque port must be a shaft end")
        shaft, gear = side["shaft"], side["gear"]
        stock, profile, origin, _ = get(shaft, "rotor")
        lands, _, slots = rotor_profile.describe(profile)
        check(not slots, "use an uncut assembled journal envelope for this model")
        material = side["rotor"]
        check(
            not {"profile", "density_kg_m3", "rpm", "loads", "bearings", "disks"}.intersection(
                material
            ),
            "shaft geometry, supports, mass and loads are derived",
        )
        rho = scalar(stock["density_kg_m3"], 0)
        mass = rotor_profile.volume(profile) * rho * 1e-9
        connection = side["connection"]
        plan = None
        if "coupling" in connection:
            plan = plans[connection["coupling"]]
            check(
                (plan["shaft"], plan["hub"]) == (shaft, gear),
                "connection belongs to another shaft or hub",
            )
            connection = couplings.bind(plan, connection)
            mass = plan["shaft_mass"]
        else:
            check(
                not any(v["shaft"] == shaft or v["hub"] == gear for v in plans.values()),
                "bind the machined coupling in the drive connection",
            )
        masses.append(dict(id=shaft, kind="shaft", mass_kg=mass))
        item, p, at, phase = get(gear, "spur")
        check(abs(phase) <= 360, "gear phase outside one turn")
        gears[gear] = dict(profile=p, at_mm=at, phase_deg=phase)
        metrics = gear_profile.describe(p)
        mass = gear_profile.volume(p) * scalar(item["density_kg_m3"], 0) * 1e-9
        if plan:
            mass = plan["hub_mass"]
            for hw in plan["aux"]:
                masses.append(dict(id=hw["id"], kind="hardware", mass_kg=hw["mass_kg"]))
        masses.append(dict(id=gear, kind="gear", mass_kg=mass))
        occupied = []

        def seat(key, pos, width, d):
            check(dist(pos[:2], origin[:2]) < 1e-8, "off-axis seat " + key)
            lo = pos[2] - origin[2]
            hi = lo + width
            section = rotor_profile.land(lands, lo, hi)
            check(section["d"] == d, "assembled seat diameter mismatch " + key)
            check(all(hi <= a or b <= lo for a, b in occupied), "axial seat overlap " + key)
            occupied.append((lo, hi))
            fits.append((shaft, key, d, width))
            return lo + width / 2

        z = seat(gear, at, p["face_mm"], p["bore_mm"])
        if plan:
            occupied.append((plan["near"] - origin[2], plan["far"] + plan["groove"] - origin[2]))
        thermal_fit = None
        for mate in model.get("mates", []):
            if (
                mate.get("kind") == "fit"
                and mate.get("a") == shaft
                and mate.get("b") == gear
                and "thermal" in mate
            ):
                from interfaces import thermal

                check(thermal_fit is None, "duplicate thermal fit")
                thermal_fit = thermal(mate["thermal"], p["bore_mm"], p["bore_mm"])
        seats = []
        limits = []
        for spec in rows(side["bearings"]):
            fields(spec, "id basis kind dynamic_N static_N limiting_rpm min_radial_N max_slope_rad")
            key = spec["id"]
            unit, f, pos, _ = get(key, "boss")
            fields(f, "shape diameter_mm bore_mm height_mm")
            d = scalar(f["bore_mm"], 0)
            width = scalar(f["height_mm"], 0)
            scalar(f["diameter_mm"], d)
            txt(unit["source"])
            masses.append(dict(id=key, kind="bearing", mass_kg=scalar(unit["unit_kg"], 0)))
            site = seat(key, pos, width, d)
            seats.append(
                dict(
                    {k: v for k, v in spec.items() if k not in ("min_radial_N", "max_slope_rad")},
                    z_mm=site,
                    bore_mm=d,
                    width_mm=width,
                )
            )
            limits.append((nn(spec["min_radial_N"]), scalar(spec["max_slope_rad"], 0)))
        check(len(seats) == 2, "two supports per shaft required")
        base = dict(
            material,
            profile=profile,
            density_kg_m3=rho,
            bearings=seats,
            disks=[dict(id=gear, z_mm=z, mass_kg=mass)],
        )
        if plan:
            for hw in plan["aux"]:
                site = z
                if hw["id"].endswith(("Left", "Right")):
                    site = (
                        plan["near" if hw["id"].endswith("Left") else "far"]
                        + plan["groove"] / 2
                        - origin[2]
                    )
                base["disks"].append(dict(id=hw["id"], z_mm=site, mass_kg=hw["mass_kg"]))
        supports.append(
            dict(
                tag=tag,
                plan=plan,
                connection=connection,
                thermal_fit=thermal_fit,
                shaft=shaft,
                gear=gear,
                origin=origin,
                profile=p,
                root=metrics["root_mm"],
                base=base,
                limits=limits,
                port=0 if side["port"] == "start" else lands[-1]["end"],
            )
        )
    check(
        {s["plan"]["id"] for s in supports if s["plan"]} == plans.keys(),
        "unrated coupling in drive model",
    )
    keys = [s["gear"] for s in supports]
    pair = gear_profile.bind(dict(c["mesh"], occurrences=keys), dict(gears=gears))
    check(
        not {"input_Nm", "input_rpm", "occurrences"}.intersection(c["mesh"]),
        "duty and gear IDs are derived",
    )
    starts = [gears[k]["at_mm"] for k in keys]
    lo = max(v[2] for v in starts)
    hi = min(v[2] + gears[k]["profile"]["face_mm"] for k, v in zip(keys, starts, strict=True))
    check(hi > lo, "no shared mesh plane")
    for s in supports:
        s["plane"] = (hi + lo) / 2 - s["origin"][2]

    angle = atan2(starts[1][1] - starts[0][1], starts[1][0] - starts[0][0])
    return supports, pair, angle, masses, fits


def bind(c, cad):
    if cad is None:
        return c
    supports, pair, _, masses, fits = components(c)
    check(cad["verification_failures"] == 0, "invalid drive assembly")
    keys = [s["gear"] for s in supports]
    installed = gear_profile.bind(dict(c["mesh"], occurrences=keys), cad)
    check(installed == pair, "gear installation differs from screen")
    for s in supports:
        if s["plan"]:
            from runcheck import exact

            key = s["plan"]["id"]
            check(
                exact(s["plan"], cad["couplings"][key])
                and any(x["id"] == key and x["passed"] for x in cad["coupling_checks"]),
                "unverified machined coupling",
            )
        r = cad["rotors"][s["shaft"]]
        check(
            all(r[k] == s["base"][k] for k in ("profile", "density_kg_m3")),
            "shaft profile mismatch",
        )
    for src in ("mates", "part_mates"):
        for shaft, key, d, width in fits:
            match = [
                m for m in cad[src] if m["kind"] == "fit" and m["a"] == shaft and m["b"] == key
            ]
            check(len(match) == 1 and match[0]["passed"], "missing measured shaft fit " + key)
            row = match[0]
            check(
                row["axis_offset_mm"] < 1e-5
                and abs(row["overlap_mm"] - width) < 1e-5
                and max(abs(row[k] - d) for k in ("shaft_mm", "bore_mm")) < 1e-5,
                "inconsistent drive journal " + key,
            )
        roll = [m for m in cad[src] if m["kind"] == "roll" and [m["a"], m["b"]] == keys]
        check(len(roll) == 1 and roll[0]["passed"], "missing measured rolling comparison")
    for x in masses:
        k = x["id"]
        articles = [a for a in cad["articles"] if k in a["occurrences"].split()]
        check(
            len(articles) == 1
            and isclose(articles[0]["mass_kg"] / articles[0]["qty"], x["mass_kg"], rel_tol=2e-7),
            "installed mass mismatch " + k,
        )
    return dict(c, measured=True)


def estimate(spec, masses):
    fields(spec, "basis currency shaft_per_kg gear_per_kg fixed_cost")
    txt(spec["basis"])
    check(spec["currency"] in ("USD", "INR", "EUR", "GBP", "JPY"), "use supported currency")
    for row in masses:
        row["variable_cost"] = row["mass_kg"] * (
            nn(spec[row["kind"] + "_per_kg"]) if row["kind"] not in ("bearing", "hardware") else 0
        )
    return dict(
        mass_kg=fsum(m["mass_kg"] for m in masses),
        currency=spec["currency"],
        unit_cost=nn(spec["fixed_cost"]) + fsum(m["variable_cost"] for m in masses),
    )
