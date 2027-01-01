"""Shared dimensions for turned solids and the rotor beam. Local Z starts at the first end."""

import math
from caseio import check, fields, scalar
from dfx_common import rows, unique
from engineering_math import name


def land(lands, lo, hi):
    matches = [s for s in lands if s["low"] <= lo < hi <= s["high"]]
    check(len(matches) == 1, "seat must lie on one straight land clear of fillets")
    return matches[0]


def describe(p):
    """Keep one distinct notch ID for each fillet and each round-ended keyseat."""
    fields(p, "shape sections fillets", "keyways")
    check(p["shape"] == "rotor", "require a rotor profile")
    sections = rows(p["sections"])
    fillets = p["fillets"]
    slots = p.get("keyways", [])
    check(
        isinstance(fillets, list)
        and isinstance(slots, list)
        and len(fillets) == len(sections) - 1
        and len(sections) + len(slots) <= 28,
        "one fillet per shoulder, at most 28 sections and slots combined",
    )
    lands = []
    ends = []
    seen = set()
    z = 0
    for s in sections:
        fields(s, "id length_mm diameter_mm")
        key = name(unique(s["id"], seen))
        end = z + scalar(s["length_mm"], 0)
        check(end > z, "indistinguishable section endpoints")
        lands.append(dict(id=key, start=z, end=end, low=z, high=end, d=scalar(s["diameter_mm"], 0)))
        z = end
    for f, left, right in zip(fillets, lands[:-1], lands[1:], strict=True):
        fields(f, "id radius_mm")
        key = name(unique(f["id"], seen))
        r = scalar(f["radius_mm"], 0)
        check(
            2 * r < abs(left["d"] - right["d"]),
            "fillet must fit a real shoulder with a remaining face",
        )
        small = min((left, right), key=lambda s: s["d"])
        if small is left:
            small["high"] -= r
        else:
            small["low"] += r
        check(small["low"] < small["high"], "fillets consume the land")
        at = left["end"]
        ends.append(
            dict(
                id=key,
                z=at,
                r=r,
                d=small["d"],
                a=at - r if small is left else at,
                b=at if small is left else at + r,
            )
        )
    keys = []
    for k in slots:
        fields(k, "id start_mm length_mm width_mm depth_mm")
        key = name(unique(k["id"], seen))
        a = scalar(k["start_mm"], 0)
        w = scalar(k["width_mm"], 0)
        b = a + scalar(k["length_mm"], w)
        s = land(lands, a, b)
        check(s["low"] < a < b < s["high"], "closed keyway needs end clearance")
        d = s["d"]
        h = scalar(k["depth_mm"], 0, d / 2)
        x = d / 2 - h
        check(
            w < d and x < math.sqrt((d / 2) ** 2 - (w / 2) ** 2),
            "keyway does not form two complete walls",
        )
        check(all(v["b"] < a or b < v["a"] for v in keys), "keyways overlap or touch")
        keys.append(dict(id=key, a=a, b=b, w=w, d=d, h=h, x=x))
    return lands, ends, keys


def volume(p):
    """Independent volume of steps, inside quarter-rounds and flat-bottom slots."""
    from scipy.integrate import quad

    lands, ends, keys = describe(p)
    v = math.fsum(math.pi * s["d"] ** 2 * (s["end"] - s["start"]) / 4 for s in lands)
    for f in ends:
        r = f["r"]
        v += math.pi * (f["d"] * r * r * (1 - math.pi / 4) + r**3 * (5 / 3 - math.pi / 2))
    for k in keys:
        R = k["d"] / 2
        w = k["w"]

        def strip(phi):
            y = w / 2 * math.sin(phi)
            length = k["b"] - k["a"] - w + w * math.cos(phi)
            return (math.sqrt(R * R - y * y) - k["x"]) * length * w * math.cos(phi)

        v -= quad(strip, 0, math.pi / 2, epsrel=1e-11)[0]
    return scalar(v, 0)


def solid(p):
    import cadquery as cq

    lands, ends, keys = describe(p)
    contour = [(0, 0)]
    for s in lands:
        contour.extend([(s["d"] / 2, s["start"]), (s["d"] / 2, s["end"])])
    contour.append((0, lands[-1]["end"]))
    body = cq.Workplane("XZ").polyline(contour).close().revolve(360, (0, 0), (0, 1)).val()
    for f in ends:
        edges = [
            e
            for e in body.Edges()
            if e.geomType() == "CIRCLE"
            and e.IsClosed()
            and abs(e.arcCenter().z - f["z"]) < 1e-7
            and abs(2 * e.radius() - f["d"]) < 1e-7
        ]
        check(len(edges) == 1, "ambiguous shaft fillet")
        body = body.fillet(f["r"], edges)
    for k in keys:
        tool = (
            cq.Workplane("YZ", origin=(k["x"], 0, (k["a"] + k["b"]) / 2))
            .slot2D(k["b"] - k["a"], k["w"], 90)
            .extrude(k["h"] + 1)
            .val()
        )
        body = body.cut(tool).clean()
    check(
        body.isValid()
        and len(body.Solids()) == 1
        and math.isclose(body.Volume(), volume(p), rel_tol=2e-7),
        "rotor geometry or volume mismatch",
    )
    return body


def records(model, cad):
    """CAD-independent binding. The export stage separately checks each solid by intersection."""
    defs = {}
    for part in model["definitions"]:
        fs = part["features"]
        if any(f["shape"] == "rotor" for f in fs):
            check(len(fs) == 1, "rotor must be the complete part")
            defs[part["id"]] = part
    result = {}
    for o in model["occurrences"]:
        if o["part"] not in defs:
            continue
        check(o.get("rotate_deg", [0, 0, 0]) == [0, 0, 0], "place the rotor along global +Z")
        part = defs[o["part"]]
        p = part["features"][0]
        rho = scalar(part["density_kg_m3"], 0)
        facts = cad["parts"][o["id"]]
        lands, ends, keys = describe(p)
        r = max(s["d"] for s in lands) / 2
        x, y, z = o.get("at_mm", [0, 0, 0])
        bounds = [[x - r, y - r, z], [x + r, y + r, z + lands[-1]["end"]]]
        machined = next(
            (v for v in cad.get("couplings", {}).values() if v["shaft"] == o["id"]), None
        )
        if machined and machined["n"] > 1:
            from itertools import product

            for i, j in product(range(machined["n"]), (-1, 1)):
                t = machined["angle"] + math.tau * i / machined["n"]
                v = complex(machined["R"] + machined["h"], j * machined["w"] / 2) * complex(
                    math.cos(t), math.sin(t)
                )
                for axis, ext in enumerate((x + v.real, y + v.imag)):
                    bounds[0][axis] = min(bounds[0][axis], ext)
                    bounds[1][axis] = max(bounds[1][axis], ext)
        check(
            all(
                math.isclose(a, b, rel_tol=0, abs_tol=1e-5)
                for side, actual in zip(bounds, facts["bounds_mm"], strict=True)
                for a, b in zip(side, actual, strict=True)
            )
            and math.isclose(
                machined["shaft_volume"] if machined else volume(p),
                facts["volume_mm3"],
                rel_tol=2e-7,
            )
            and facts["face_types"].get("TORUS", 0) == len(ends),
            "shaft STEP does not match profile",
        )
        result[o["id"]] = dict(profile=p, density_kg_m3=rho)
        if machined:
            result[o["id"]]["coupling"] = machined["id"]
    return result


def bind(params, geometry):
    key = name(params.pop("occurrence"))
    check(geometry and key in geometry.get("rotors", {}), "bind a generated rotor occurrence")
    check(
        not {"profile", "density_kg_m3"}.intersection(params),
        "do not override CAD dimensions or density",
    )
    check(
        "coupling" not in geometry["rotors"][key],
        "use drivetrain for a shaft with coupled machining",
    )
    return {**params, **geometry["rotors"][key]}
