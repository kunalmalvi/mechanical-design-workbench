"""Compile a removable parallel key or integral straight spline on a common installed pilot.

Only this module derives the cut dimensions, mass changes and load-bearing lengths.
All lengths in mm. No CAD kernel needed for planning or evidence replay.
"""

from copy import deepcopy
from math import asin, cos, dist, hypot, pi, radians, sin, sqrt, degrees, atan2
from caseio import check, count, fields, scalar
from dfx_common import nn, rows, txt, unique
from engineering_math import name
import rotor_profile, gear_profile

TABLES = ("coupling_checks", "coupling_dimensions", "service_routes", "constraint_stages")


def area(R, w, top):
    """Slot area outside the pilot circle and the radial centroid coordinate."""
    u = w / 2
    a = w * top - u * sqrt(R**2 - u**2) - R**2 * asin(u / R)
    return scalar(a, 0), (w * (top**2 - R**2) / 2 + w**3 / 24) / a


def expand(model):
    if "couplings" not in model:
        return model, {}
    out = deepcopy(model)
    specs = rows(out.pop("couplings"))

    def index(records):
        seen = set()
        return {name(unique(r["id"], seen)): r for r in rows(records)}

    defs = index(out["definitions"])
    occ = index(out["occurrences"])
    plans = {}
    used = set()
    seen = set()

    def feature(key):
        check(key in occ and key not in used, "missing or reused coupling component")
        used.add(key)
        o = occ[key]
        part = defs[o["part"]]
        check(
            len(part["features"]) == 1 and sum(i["part"] == o["part"] for i in occ.values()) == 1,
            "give each machined component a distinct blank",
        )
        rho = scalar(part["density_kg_m3"], 0)
        at = o.get("at_mm", [0, 0, 0])
        check(len(at) == 3, "require XYZ")
        rot = o.get("rotate_deg", [0, 0, 0])
        check(len(rot) == 3 and rot[:2] == [0, 0], "coupling requires parallel +Z")
        return part["features"][0], [scalar(v) for v in at], scalar(rot[2]), rho

    for c in specs:
        kind = c["kind"]
        check(kind in ("key", "spline"), "require key or spline")
        key = name(unique(c["id"], seen))
        fields(
            c,
            "id shaft hub kind basis material revision density_kg_m3 clock_deg width_mm length_mm hub_depth_mm side_gap_mm top_gap_mm max_lash_deg min_rim_mm rings "
            + ("shaft_depth_mm" if kind == "key" else "teeth"),
            "path_allowance",
        )
        if kind == "spline":
            t = scalar(c["teeth"])
            check(t == int(t), "require whole teeth")
            n = count(int(t), 2, 64)
        else:
            n = 1
        a, b = c["shaft"], c["hub"]
        shaft, origin, angle, shaft_rho = feature(a)
        hub, at, phase, hub_rho = feature(b)
        lands, _, slots = rotor_profile.describe(shaft)
        check(
            not slots and not angle and dist(origin[:2], at[:2]) < 1e-9,
            "require a coaxial rotor without existing cuts",
        )
        gear = hub["shape"] == "spur"
        if gear:
            root = gear_profile.describe(hub)["root_mm"]
            face = hub["face_mm"]
            gross = gear_profile.volume(hub)
        else:
            fields(hub, "shape diameter_mm bore_mm height_mm")
            check(
                hub["shape"] == "boss" and not phase,
                "require a spur gear or unrotated annular boss",
            )
            root = scalar(hub["diameter_mm"], 0) / 2
            face = scalar(hub["height_mm"], 0)
            gross = pi * (root**2 - (hub["bore_mm"] / 2) ** 2) * face
        R = scalar(hub["bore_mm"], 0) / 2
        w = scalar(c["width_mm"], 0, 2 * R)
        W = w + 2 * scalar(c["side_gap_mm"], 0)
        h = scalar(c["hub_depth_mm"], 0)
        H = h + scalar(c["top_gap_mm"], 0)
        angle = radians(scalar(c["clock_deg"], -361, 361))
        # First top corner to touch the side wall when rotated about the centred pilot.
        check(W < 2 * R * sin(pi / (2 * n)), "crossed or oversized slots")
        tip = hypot(R + h, w / 2)
        takeup = asin(W / (2 * tip)) - atan2(w / 2, R + h)
        check(
            takeup < pi / n and tip * cos(max(0, atan2(w / 2, R + h) - takeup)) < R + H,
            "top corner bottoms before flank contact",
        )
        lash = 2 * degrees(takeup)
        rim = root - hypot(R + H, W / 2)
        check(rim > 0, "crossed slots or cut through hub rim")
        length = scalar(c["length_mm"], 0)
        check(length <= face, "feature extends past hub")
        depth = scalar(c["shaft_depth_mm"], 0, R) if n == 1 else 0
        if n == 1:
            check(
                length > w and R - depth < sqrt(R**2 - (w / 2) ** 2),
                "closed key needs two complete straight flanks",
            )
        r = c["rings"]
        fields(
            r,
            "basis depth_mm width_mm play_mm spacing_mm split_deg outer_mm tool_mm max_float_mm capacity_N root_factor",
        )
        txt(r["basis"])
        gr = R - scalar(r["depth_mm"], 0, R)
        width = scalar(r["width_mm"], 0)
        play = scalar(r["play_mm"], 0)
        groove = width + play
        gap = scalar(r["spacing_mm"], 0)
        endplay = 2 * (gap + play)
        rr = scalar(r["outer_mm"], 2 * R, 2 * root) / 2
        tool = scalar(r["tool_mm"], 2 * (rr + R - gr)) / 2
        split = scalar(r["split_deg"], 0, 120)
        scalar(r["capacity_N"], 0)
        check(scalar(r["root_factor"]) >= 1, "invalid groove factor")
        zz = at[2]
        near = zz - gap - groove
        far = zz + face + gap
        L = rotor_profile.land(lands, near - origin[2], far + groove - origin[2])
        check(
            L["d"] == 2 * R
            and L["low"] < near - origin[2]
            and far + groove - origin[2] < L["high"],
            "two grooves need end clearance on one matching straight land",
        )
        z = zz + (face - length) / 2
        # Largest one-sided shift from centred position, at opposite ring wall.
        straight = length - w if n == 1 else length
        engagement = min(straight, (face + straight) / 2 - endplay / 2)
        check(engagement > 0, "possible loss of flank engagement")
        f = [m for m in out["mates"] if m["kind"] == "fit" and m["a"] == a and m["b"] == b]
        check(len(f) == 1, "require one explicit shaft to hub fit")
        cut, cx = area(R, W, R + H)
        removed = n * cut * face
        volume = scalar(gross - removed, 0)
        x, y, _ = at
        center = [x, y, zz + face / 2]
        if n == 1:
            center[0] -= cos(angle) * cx * removed / volume
            center[1] -= sin(angle) * cx * removed / volume
        shaft_volume = rotor_profile.volume(shaft) - 2 * pi * (R**2 - gr**2) * groove
        aux = []
        rho = scalar(c["density_kg_m3"], 0)
        detail = dict(
            material=txt(c["material"]),
            revision=txt(c["revision"]),
            density_kg_m3=rho,
            source=txt(c["basis"]),
        )

        def add(suffix, feature, pos, rot, v, offset, color):
            oid = name(key + suffix)
            pid = name(oid + "Part")
            check(oid not in occ and pid not in defs, "generated hardware ID collision")
            defs[pid] = dict(id=pid, features=[feature], **detail)
            occ[oid] = dict(
                id=oid, part=pid, at_mm=pos, rotate_deg=rot, explode_mm=offset, color=color
            )
            out["definitions"].append(defs[pid])
            out["occurrences"].append(occ[oid])
            aux.append(dict(id=oid, volume_mm3=v, mass_kg=v * rho * 1e-9))

        if n == 1:
            slot = dict(
                id="Pocket", start_mm=z - origin[2], length_mm=length, width_mm=w, depth_mm=depth
            )
            shaft_volume += rotor_profile.volume(
                dict(shaft, keyways=[slot])
            ) - rotor_profile.volume(shaft)
            v = (w * (length - w) + pi * w * w / 4) * (depth + h)
            add(
                "Key",
                dict(shape="slot", length_mm=length, width_mm=w, depth_mm=depth + h),
                [x + (R - depth) * cos(angle), y + (R - depth) * sin(angle), z + length / 2],
                [0, 90, c["clock_deg"]],
                v,
                [25 * cos(angle), 25 * sin(angle), 0],
                "#FFB42C",
            )
        else:
            shaft_volume += n * length * area(R, w, R + h)[0]
        for suffix, base, sign in (("Left", near, -1), ("Right", far, 1)):
            add(
                suffix,
                dict(
                    shape="split_ring",
                    outer_mm=2 * rr,
                    bore_mm=2 * gr,
                    width_mm=width,
                    split_deg=split,
                ),
                [x, y, base + play / 2],
                [0, 0, 0],
                pi * (rr**2 - gr**2) * width * (1 - split / 360),
                [0, 0, sign * (face + 10)],
                "#B45550",
            )
        plans[key] = dict(
            lash_deg=lash,
            max_lash_deg=scalar(c["max_lash_deg"], 0),
            id=key,
            shaft=a,
            hub=b,
            kind=kind,
            gear=gear,
            origin=origin,
            at=at,
            angle=angle,
            n=n,
            R=R,
            w=w,
            W=W,
            h=h,
            H=H,
            depth=depth,
            face=face,
            length=length,
            z=z,
            root=root,
            gr=gr,
            rr=rr,
            near=near,
            far=far,
            groove=groove,
            tool=tool,
            land=[L["low"] + origin[2], L["high"] + origin[2]],
            lands=lands,
            ring=r,
            fit=f[0]["id"],
            engaged_mm=engagement,
            endplay_mm=endplay,
            rim_mm=rim,
            min_rim_mm=scalar(c["min_rim_mm"], 0),
            max_float_mm=scalar(r["max_float_mm"], 0),
            shaft_volume=scalar(shaft_volume, 0),
            hub_volume=volume,
            hub_center=center,
            shaft_mass=shaft_volume * shaft_rho * 1e-9,
            hub_mass=volume * hub_rho * 1e-9,
            aux=aux,
        )
        if "path_allowance" in c:
            spec = c["path_allowance"]
            fields(spec, "basis moving_mm obstacle_mm setup_mm min_gap_mm")
            txt(spec["basis"])
            scalar(spec["min_gap_mm"], 1e-9)
            plans[key]["path_reserve_mm"] = scalar(sum(nn(spec[k]) for k in (
                "moving_mm", "obstacle_mm", "setup_mm", "min_gap_mm"
            )))
    return out, plans


def bind(p, k):
    """No independent length, tooth count or retention capacity in the strength input."""
    fields(
        k,
        "coupling basis factor retention_N shear_limit_MPa contact_limit_MPa root_shear_limit_MPa root_factor",
        "sharing_ratio" if p["n"] > 1 else "",
    )
    check(k["coupling"] == p["id"], "wrong coupling ID")
    v = {a: b for a, b in k.items() if a != "coupling"}
    if p["n"] > 1:
        v.update(teeth=p["n"])
    return dict(
        v,
        kind=p["kind"],
        width_mm=p["w"],
        engaged_mm=p["engaged_mm"],
        shaft_depth_mm=p["depth"] or p["h"],
        hub_depth_mm=p["h"],
        retention_capacity_N=p["ring"]["capacity_N"],
    )


def checks(p):
    from interfaces import limits

    row = limits(
        dict(
            id=p["id"],
            shaft=p["shaft"],
            hub=p["hub"],
            kind=p["kind"],
            teeth=p["n"],
            lash_deg=p["lash_deg"],
            max_lash_deg=p["max_lash_deg"],
            engaged_mm=p["engaged_mm"],
            rim_mm=p["rim_mm"],
            endplay_mm=p["endplay_mm"],
            radial_location="pilot",
            rotation="flanks",
            axial_location="two split rings",
            retention_capacity_N=p["ring"]["capacity_N"],
        ),
        dict(rim=p["rim_mm"] - p["min_rim_mm"], float=p["max_float_mm"] - p["endplay_mm"]),
    )

    if p["lash_deg"] > p["max_lash_deg"]:
        row.update(passed=False, failed=(row["failed"] + " lash").strip())
    return row


def constraint_stages(p):
    """Incremental, bilateral restraint rank after clearance take-up, relative to the shaft."""
    import numpy as np

    # Normal velocity at each point is n.v + (r cross n).omega. Scale rotations
    # with the pilot radius. Axial stations are relative to the hub mid-plane.
    radius = p["R"]
    half = p["face"] / (2 * radius)
    a = p["angle"]
    rows = []

    def record(stage, active):
        rows.extend(active)
        rank = int(np.linalg.matrix_rank(np.array(rows, dtype=float), tol=1e-10))
        return dict(id=p["id"], stage=stage, constraints=len(rows), rank=rank, free_dof=6 - rank)

    pilot = []
    for z in (-half, half):
        pilot.extend(([1, 0, 0, 0, z, 0], [0, 1, 0, -z, 0, 0]))
    yield record("pilot", pilot)
    yield record("loaded flank", [[-sin(a), cos(a), 0, 0, 0, 1 + p["h"] / (2 * radius)]])
    yield record("axial stops", [[0, 0, 1, 0, 0, 0]])


def dimensions(p):
    """Nominal quantities from geometry, independent of the solid operations."""
    v = {p["shaft"] + ".volume": p["shaft_volume"], p["hub"] + ".volume": p["hub_volume"]}
    v.update({a["id"] + ".volume": a["volume_mm3"] for a in p["aux"]})
    r = p["ring"]
    for side, start in (("left", p["near"]), ("right", p["far"])):
        v[side + ".groove_diameter"] = 2 * p["gr"]
        v[side + ".groove_start"] = start
        v[side + ".groove_width"] = p["groove"]
        v[side + ".ring_start"] = start + r["play_mm"] / 2
        v[side + ".ring_width"] = r["width_mm"]
        v[side + ".ring_ID"] = 2 * p["gr"]
        v[side + ".ring_OD"] = 2 * p["rr"]

    def plane(label, r, w, z, length, n, capsule=False):
        for i in range(n):
            k = label + str(i + 1) + "."
            v[k + "radius"] = r
            v[k + "width"] = w
            v[k + "angle_error"] = 0
            v[k + "start"] = z
            v[k + "length"] = length
            v[k + "area"] = length * w - (1 - pi / 4) * w * w if capsule else length * w

    plane("slot", p["R"] + p["H"], p["W"], p["at"][2], p["face"], p["n"])
    if p["n"] == 1:
        plane("pocket", p["R"] - p["depth"], p["w"], p["z"], p["length"], 1, True)
        plane("key", p["R"] + p["h"], p["w"], p["z"], p["length"], 1, True)
    else:
        plane("rib", p["R"] + p["h"], p["w"], p["z"], p["length"], p["n"])
    return v


def routes(model, p):
    """Straight axial removal. Only explicitly fitted annular parts may come off first."""
    defs = {v["id"]: v["features"] for v in model["definitions"]}
    occ = {o["id"]: o for o in model["occurrences"]}
    x, y, z = p["at"]
    for sign, side in ((-1, "Left"), (1, "Right")):
        region = p["near"] if sign < 0 else p["far"] + p["groove"]

        def outward(z0):
            return sign * (z0 - region) >= -1e-8

        def clear(z0, d):
            return all(
                s["d"] <= d
                for s in p["lands"]
                if sign * (p["origin"][2] + s["end" if sign > 0 else "start"] - z0) > 1e-8
            )

        movable = []
        for m in model["mates"]:
            if m["a"] != p["shaft"] or m["kind"] != "fit" or m["b"] == p["hub"]:
                continue
            o = occ[m["b"]]
            f = defs[o["part"]]
            if (
                len(f) != 1
                or set(f[0]) != {"shape", "diameter_mm", "bore_mm", "height_mm"}
                or f[0]["shape"] != "boss"
                or any(o.get("rotate_deg", []))
            ):
                continue
            X, Y, Z = o.get("at_mm", [0, 0, 0])
            F = f[0]
            edge = Z if sign > 0 else Z + F["height_mm"]
            if hypot(X - x, Y - y) < 1e-8 and outward(edge) and clear(edge, F["bore_mm"]):
                movable.append((sign * edge, m["b"], F["diameter_mm"] / 2, edge))
        movable.sort(reverse=True)
        skip = {p["shaft"], p["hub"], *(v["id"] for v in p["aux"])}
        obstacles = {}
        for _, k, radius, edge in movable:
            skip.add(k)
            obstacles["slide." + k] = (radius, edge, sorted(set(occ) - skip))
        gate = p["far"] if sign > 0 else p["near"] + p["groove"]
        obstacles["ring_tool"] = (p["tool"], gate, sorted(set(occ) - skip))
        obstacles["withdraw"] = (0, z if sign > 0 else z + p["face"], sorted(set(occ) - skip))
        sequence = [v[1] for v in movable] + [p["id"] + side, p["hub"]]
        yield dict(
            side=side,
            sign=sign,
            shaft_clear=clear(region, 2 * p["R"]),
            obstacles=obstacles,
            remove=" > ".join(sequence),
            install=" > ".join(reversed(sequence)),
        )


def assess(model, plans, cad, observations):
    checks_out = []
    constraints = []
    measures = []
    access = []
    check(set(observations) == {"assembly", "parts"}, "missing coupling source")
    for src, raw in observations.items():
        check(raw.keys() == plans.keys(), "coupling coverage mismatch")
    for key, p in plans.items():
        row = checks(p)
        stages = list(constraint_stages(p))
        constraints.extend(stages)
        row["free_dof_after_takeup"] = stages[-1]["free_dof"]
        if row["free_dof_after_takeup"]:
            row.update(passed=False, failed=(row["failed"] + " underconstrained").strip())
        expected = dimensions(p)
        blocked = set()
        for src in ("assembly", "parts"):
            observed = observations[src][key]
            fields(observed, "dimensions routes")
            facts = observed["dimensions"]
            check(expected.keys() == facts.keys(), "missing interface dimension")
            for k, v in expected.items():
                value = scalar(facts[k])
                tol = max(1e-5, abs(v) * 2e-7 if k.endswith((".area", ".volume")) else 0)
                check(abs(value - v) <= tol, "STEP feature mismatch " + key + " " + k)
                unit = "mm3" if k.endswith(".volume") else "mm2" if k.endswith(".area") else "mm"
                measures.append(
                    dict(
                        id=key,
                        source=src,
                        feature=k,
                        unit=unit,
                        expected=v,
                        measured=value,
                        error=value - v,
                        tolerance=tol,
                    )
                )
            for item in (p["shaft"], p["hub"], *[v["id"] for v in p["aux"]]):
                check(
                    abs(cad["parts"][item]["volume_mm3"] - facts[item + ".volume"])
                    <= max(1e-5, 2e-7 * facts[item + ".volume"]),
                    "component volume mismatch",
                )
            check(observed["routes"].keys() == {"Left", "Right"}, "missing service directions")
            for route in routes(model, p):
                side = route["side"]
                facts = observed["routes"][side]
                check(facts.keys() == route["obstacles"].keys(), "missing approach")
                ob = [] if route["shaft_clear"] else ["shaft_step"]
                gaps = {}
                for operation, (_, _, targets) in route["obstacles"].items():
                    check(sorted(facts[operation]) == targets, "unexamined obstacle")
                    for k in targets:
                        value = facts[operation][k]
                        pair = operation + "/" + k
                        if "path_reserve_mm" in p:
                            fields(value, "intersection_mm3 gap_mm")
                            gaps[pair] = nn(value["gap_mm"])
                            if (nn(value["intersection_mm3"]) > 1e-6
                                    or gaps[pair] < p["path_reserve_mm"] - 1e-9):
                                ob.append(pair)
                        elif nn(value) > 1e-6:
                            ob.append(pair)
                extra = {}
                if "path_reserve_mm" in p:
                    nearest = min(gaps, key=gaps.get) if gaps else None
                    extra.update(nearest=nearest, closest_mm=gaps.get(nearest),
                                 required_mm=p["path_reserve_mm"],
                                 margin_mm=gaps[nearest] - p["path_reserve_mm"] if gaps else None)
                if ob:
                    blocked.add(side)
                access.append(
                    dict(
                        id=key,
                        source=src,
                        exit=side,
                        remove=route["remove"],
                        install=route["install"],
                        failed=" ".join(ob),
                        passed=not ob,
                        **extra,
                    )
                )
        row["exit"] = " ".join(s for s in ("Left", "Right") if s not in blocked)
        if not row["exit"]:
            row.update(passed=False, failed=(row["failed"] + " service").strip())
        checks_out.append(row)
    return dict(zip(TABLES, (checks_out, measures, access, constraints), strict=True))
