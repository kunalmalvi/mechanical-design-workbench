"""Compile through joints into ordinary assembly features and bind their load sites."""

from copy import deepcopy
from math import dist, sqrt
from caseio import check, fields, scalar
from dfx_common import nn, rows, txt, unique
from engineering_math import name
from interfaces import limits

RATINGS = "shear_limit_N tension_limit_N compression_limit_N"
HARDWARE = "shaft_mm bore_mm head_af_mm nut_af_mm head_height_mm nut_height_mm length_mm"
LIMITS = (
    "shaft_pm_mm bore_pm_mm radial_shift_mm min_radial_gap_mm max_diametral_mm "
    "min_edge_mm min_web_mm min_seat_mm stack_pm_mm min_projection_mm max_projection_mm "
    "drill_depth_mm head_tool_mm nut_tool_mm tool_allowance_mm"
)


def validate_bindings(case):
    """Require one-to-one mounting sites in every validation load tree."""
    model = case.get("assembly", {})
    ids = set()
    expected = (
        {name(unique(x["id"], ids)) for x in rows(model["mounts"])} if "mounts" in model else set()
    )
    paired = any("joint" in m for m in model.get("mounts", []))
    if paired:
        from fasteners import structure

        for m in model["mounts"]:
            if "joint" in m:
                structure(m["joint"])
    paths = 0
    for phase in ("screen", "validation"):
        for a in case.get(phase, {}).get("analyses", []):
            if a["solver"] != "loadpath":
                continue
            path = a["case"]
            nodes = rows(path["nodes"])
            for node in nodes:
                check(
                    not {"occurrences", "connection"}.intersection(node.get("bolts", {})),
                    "occurrences are assigned by mount binding",
                )
            check(
                ("return_loads" in path) == (paired and phase == "validation"),
                "joint checks require return_loads in validation only",
            )
            bound = [x for x in nodes if "mount" in x]
            if phase == "screen" or not expected:
                check(not bound, "mount needs the generated assembly in validation")
                continue
            paths += 1
            for node in bound:
                fields(node, "id parent mount")
                name(node["mount"])
            check(
                len(bound) == len(expected) and {x["mount"] for x in bound} == expected,
                "bind each assembly mount exactly once per validation loadpath",
            )
            parents = {x["id"]: x["parent"] for x in nodes}
            for endpoint in ("loads", "return_loads") if paired else ("loads",):
                reached = set()
                for load in rows(path[endpoint]):
                    key = load["node"]
                    while key is not None and key not in reached:
                        reached.add(key)
                        check(key in parents, "unknown loadpath node")
                        key = parents[key]
                check(
                    all(x["id"] in reached for x in bound),
                    endpoint + " leaves a mount without an applied load path",
                )
    check(not expected or paths, "mounts require validation loadpath")


def bind(params, geometry):
    for node in params["nodes"]:
        if "mount" in node:
            fields(node, "id parent mount")
            key = node.pop("mount")
            check(geometry and key in geometry.get("mounts", {}), "unknown assembly mount")
            joint = geometry["mounts"][key]
            sites = joint["sites"]
            node["at_mm"] = [0, 0, joint["plane_mm"]]
            node["bolts"] = dict(
                joint["ratings"],
                xy_mm=[s["xy_mm"] for s in sites],
                occurrences=[s["bolt"] for s in sites],
            )
            if "connection" in joint:
                node["bolts"]["connection"] = joint["connection"]
    return params


def vector(v, n=3):
    check(isinstance(v, list) and len(v) == n, "wrong mount coordinate dimension")
    return [scalar(x) for x in v]


def stock(model, key, used):
    matches = [x for x in model["occurrences"] if x["id"] == key]
    check(len(matches) == 1, "mount needs one named occurrence per plate")
    o = matches[0]
    part = o["part"]
    check(
        sum(x["part"] == part for x in model["occurrences"]) == 1 and part not in used,
        "use a distinct blank definition for each mounted plate",
    )
    used.add(part)
    defs = [p for p in model["definitions"] if p["id"] == part]
    check(len(defs) == 1 and len(defs[0]["features"]) == 1, "mount needs a single box blank")
    p = defs[0]
    f = p["features"][0]
    check(
        f["shape"] == "box"
        and f.get("action", "add") == "add"
        and not any(vector(o.get("rotate_deg", [0] * 3)) + vector(f.get("rotate_deg", [0] * 3))),
        "mount plates must be unrotated box blanks",
    )
    check("unit_kg" not in p, "do not use fixed blank mass for drilled parts")
    offset = vector(o.get("at_mm", [0] * 3))
    lo = [a + b for a, b in zip(offset, vector(f.get("at_mm", [0] * 3)), strict=True)]
    size = vector(f["size_mm"])
    check(min(size) > 0, "positive stock dimensions")
    hi = [a + b for a, b in zip(lo, size, strict=True)]
    return dict(id=key, lo=lo, hi=hi, depth=size[2], offset=offset), p["features"]


def hexagon(af, height):
    r = af / sqrt(3)
    return dict(
        shape="profile",
        depth_mm=height,
        xy_mm=[
            [r, 0],
            [r / 2, af / 2],
            [-r / 2, af / 2],
            [-r, 0],
            [-r / 2, -af / 2],
            [r / 2, -af / 2],
        ],
    )


def hardware(model, key, h):
    fields(h, "material revision source " + HARDWARE, "bolt_kg nut_kg")
    detail = {k: txt(h[k]) for k in ("material", "revision", "source")}
    for k in HARDWARE.split():
        scalar(h[k], 0)
    d = h["shaft_mm"]
    check(d < min(h["head_af_mm"], h["nut_af_mm"]), "shank must fit inside both hexes")
    shank = dict(
        shape="cylinder", diameter_mm=d, length_mm=h["length_mm"], at_mm=[0, 0, -h["length_mm"]]
    )
    thread = dict(
        shape="cylinder",
        diameter_mm=d,
        length_mm=h["nut_height_mm"] + 2,
        action="cut",
        at_mm=[0, 0, -1],
    )
    for suffix, features in (
        ("Bolt", [hexagon(h["head_af_mm"], h["head_height_mm"]), shank]),
        ("Nut", [hexagon(h["nut_af_mm"], h["nut_height_mm"]), thread]),
    ):
        article = dict(detail, id=name(key + suffix), features=features)
        mass = suffix.lower() + "_kg"
        if mass in h:
            article["unit_kg"] = scalar(h[mass], 0)
        model["definitions"].append(article)


def expand(model):
    if "mounts" not in model:
        return model, {}
    model = deepcopy(model)
    mounts = rows(model.pop("mounts"))
    fields(model, "definitions occurrences mates")
    plans = {}
    seen = set()
    used = set()
    for m in mounts:
        fields(m, "id upper lower xy_mm hardware ratings limits", "joint")
        key = name(unique(m["id"], seen))
        h, v, r = m["hardware"], m["limits"], m["ratings"]
        fields(r, "basis " + RATINGS)
        txt(r["basis"])
        for field in RATINGS.split():
            scalar(r[field], 0)
        fields(v, LIMITS)
        for field in LIMITS.split():
            nn(v[field])
        check(v["min_projection_mm"] <= v["max_projection_mm"], "reversed projection bounds")
        hardware(model, key, h)
        d, D = h["shaft_mm"], h["bore_mm"]
        check(v["shaft_pm_mm"] < d and v["bore_pm_mm"] < D, "nonpositive limiting diameter")
        (upper, uf), (lower, lf) = [stock(model, m[k], used) for k in ("upper", "lower")]
        plane = upper["lo"][2]
        check(abs(plane - lower["hi"][2]) <= 1e-9, "mount stock must meet at a common plane")
        top, bottom = upper["hi"][2], lower["lo"][2]
        positions = [vector(p, 2) for p in rows(m["xy_mm"])]
        check(len(positions) <= 1000, "split large groups")
        sites = []
        for i, (x, y) in enumerate(positions, 1):
            bolt, nut = [name(key + s + str(i)) for s in ("Bolt", "Nut")]
            for ident, part, z, color, dz in (
                (bolt, key + "Bolt", top, "#DB9C45", h["length_mm"] * 1.5),
                (nut, key + "Nut", bottom - h["nut_height_mm"], "#C78139", -h["length_mm"]),
            ):
                model["occurrences"].append(
                    dict(id=ident, part=part, at_mm=[x, y, z], color=color, explode_mm=[0, 0, dz])
                )
            edge = min(
                min(x - p["lo"][0], y - p["lo"][1], p["hi"][0] - x, p["hi"][1] - y)
                for p in (upper, lower)
            )
            pitch = min(
                (dist((x, y), pt) for j, pt in enumerate(positions, 1) if i != j), default=None
            )
            check(
                edge > D / 2 and (pitch is None or pitch > D),
                "mount requires complete, separate bores inside both blanks",
            )
            sites.append(dict(bolt=bolt, nut=nut, xy_mm=[x, y], edge_mm=edge, pitch_mm=pitch))
            for side, p, features in (
                ("Top", upper, uf),
                ("Bottom", lower, lf),
                ("Nut", None, None),
            ):
                if p:
                    ox, oy, oz = p["offset"]
                    features.append(
                        dict(
                            shape="cylinder",
                            diameter_mm=D,
                            length_mm=p["depth"] + 2,
                            action="cut",
                            at_mm=[x - ox, y - oy, p["lo"][2] - oz - 1],
                        )
                    )
                mate = dict(
                    id=name(bolt + side),
                    kind="fit",
                    a=bolt,
                    b=p["id"] if p else nut,
                    shaft_mm=d,
                    bore_mm=D if p else d,
                    shaft_axis_mm=[x, y, top - h["length_mm"] / 2],
                    bore_axis_mm=[
                        x,
                        y,
                        p["lo"][2] + p["depth"] / 2 if p else bottom - h["nut_height_mm"] / 2,
                    ],
                    joint_axis=True,
                    max_offset_mm=v["radial_shift_mm"] if p else 0,
                    min_overlap_mm=p["depth"] if p else h["nut_height_mm"],
                    clearance_mm=[0, v["max_diametral_mm"] if p else 0],
                )
                if p:
                    mate["variation"] = dict(
                        shaft_pm_mm=v["shaft_pm_mm"],
                        bore_pm_mm=v["bore_pm_mm"],
                        radial_shift_mm=v["radial_shift_mm"],
                        axial_shift_mm=0,
                        min_radial_gap_mm=v["min_radial_gap_mm"],
                    )
                model["mates"].append(mate)
        plans[key] = dict(
            upper=upper, lower=lower, plane_mm=plane, hardware=h, ratings=r, limits=v, sites=sites
        )
        if "joint" in m:
            from fasteners import connection, validate

            data = connection(plans[key], m["joint"])
            validate(data)
            plans[key]["connection"] = data
    return model, plans


def corridors(plans, ids):
    for key, joint in plans.items():
        v = joint["limits"]
        for s in joint["sites"]:
            exclude = {joint[k]["id"] for k in ("upper", "lower")} | {s["bolt"], s["nut"]}
            targets = [k for k in ids if k not in exclude]
            for side in ("head", "nut"):
                upper = side == "head"
                z = joint["upper"]["hi"][2] if upper else joint["lower"]["lo"][2]
                radius = (
                    scalar(v[side + "_tool_mm"], 0) / 2
                    + v["tool_allowance_mm"]
                    + v["radial_shift_mm"]
                )
                yield (
                    dict(
                        mount=key,
                        bolt=s["bolt"],
                        side=side,
                        xy_mm=s["xy_mm"],
                        seat_mm=z,
                        radius_mm=radius,
                    ),
                    targets,
                )


def assess(plans, ids, observed):
    """Recompute all machining, grip, seating and tool gates from ordered evidence."""
    checks = []
    for key, j in plans.items():
        h, v = j["hardware"], j["limits"]
        shift = v["radial_shift_mm"]
        hole = (h["bore_mm"] + v["bore_pm_mm"]) / 2
        grip = j["upper"]["depth"] + j["lower"]["depth"]
        tip = h["length_mm"] - grip - h["nut_height_mm"]
        thread = {}
        thread_margins = {}
        if "connection" in j:
            from fasteners import engagement

            thread, thread_margins = engagement(j["connection"])
        for s in j["sites"]:
            edge = s["edge_mm"] - shift
            margins = dict(
                edge=edge - hole - v["min_edge_mm"],
                support=edge - max(h["head_af_mm"], h["nut_af_mm"]) / sqrt(3),
                seat=min(h["head_af_mm"], h["nut_af_mm"]) / 2 - hole - shift - v["min_seat_mm"],
                projection_min=tip - v["stack_pm_mm"] - v["min_projection_mm"],
                projection_max=v["max_projection_mm"] - tip - v["stack_pm_mm"],
                drill_depth=v["drill_depth_mm"] - max(j["upper"]["depth"], j["lower"]["depth"]),
            )
            if s["pitch_mm"] is not None:
                margins["web"] = s["pitch_mm"] - 2 * (hole + shift) - v["min_web_mm"]
            for side in ("head", "nut"):
                margins[side + "_socket"] = v[side + "_tool_mm"] / 2 - h[side + "_af_mm"] / sqrt(3)
            margins.update(thread_margins)
            record = dict(
                **thread,
                mount=key,
                bolt=s["bolt"],
                nut=s["nut"],
                x_mm=s["xy_mm"][0],
                y_mm=s["xy_mm"][1],
                grip_mm=grip,
                projection_mm=tip,
                **{k + "_margin_mm": val for k, val in margins.items()},
            )
            limits(record, margins)
            # Fractional turns cannot be rounded up by dimensional matching tolerance.
            for k, margin in thread_margins.items():
                if margin < 0 and k not in record["failed"].split():
                    record["passed"] = False
                    record["failed"] = (record["failed"] + " " + k).strip()
            checks.append(record)
    access = []
    fields(observed, "assembly parts")
    for source in ("assembly", "parts"):
        check(isinstance(observed[source], list), "expected measured tool gaps")
        for (probe, targets), record in zip(corridors(plans, ids), observed[source], strict=True):
            fields(record, "bolt side gaps_mm")
            gaps = record["gaps_mm"]
            check(
                record["bolt"] == probe["bolt"]
                and record["side"] == probe["side"]
                and isinstance(gaps, dict)
                and list(gaps) == targets,
                "incomplete or swapped mount corridor",
            )
            nearest = min(targets, key=lambda k: nn(gaps[k]), default=None)
            gap = gaps.get(nearest)
            access.append(
                dict(
                    source=source,
                    mount=probe["mount"],
                    bolt=probe["bolt"],
                    side=probe["side"],
                    radius_mm=probe["radius_mm"],
                    seat_mm=probe["seat_mm"],
                    nearest=nearest or "",
                    residual_mm=gap,
                    passed=gap is None or gap > 1e-7,
                )
            )
    return checks, access


def check_positions(plans, measurements):
    """Tie the load plane, site coordinates and grip to each reopened shaft and bore."""
    from interfaces import MATCH_MM

    index = {r["id"]: r for r in measurements}
    for joint in plans.values():
        top = joint["upper"]["hi"][2]
        bottom = joint["lower"]["lo"][2]
        tip = top - joint["hardware"]["length_mm"]
        for site in joint["sites"]:
            x, y = site["xy_mm"]
            for side, z0, z1 in (
                ("Top", joint["plane_mm"], top),
                ("Bottom", bottom, joint["plane_mm"]),
                ("Nut", bottom - joint["hardware"]["nut_height_mm"], bottom),
            ):
                row = index[site["bolt"] + side]
                origin = vector(row["shaft_origin_mm"])
                axis = vector(row["shaft_direction"])

                def ends(a, b):
                    return sorted(
                        ([p + s * u for p, u in zip(origin, axis, strict=True)] for s in (a, b)),
                        key=lambda p: p[2],
                    )

                for actual, expected in zip(
                    ends(0, row["shaft_length_mm"])
                    + ends(row["bore_start_mm"], row["bore_end_mm"]),
                    (tip, top, z0, z1),
                    strict=True,
                ):
                    check(
                        dist(actual, [x, y, expected]) <= MATCH_MM,
                        "STEP site differs from load pattern or grip",
                    )
