"""Unshifted external spur teeth with tangent circular root blends. Lengths in mm."""

from cmath import rect
from math import (
    atan,
    atan2,
    comb,
    cos,
    factorial,
    hypot,
    isclose,
    pi,
    radians,
    remainder,
    sqrt,
    tan,
    tau,
)
from caseio import check, fields, scalar
from engineering_math import name


def describe(p):
    fields(p, "shape teeth module_mm pressure_deg thin_mm fillet_mm face_mm bore_mm")
    check(p["shape"] == "spur", "expected an external involute profile")
    z = scalar(p["teeth"])
    check(8 <= z <= 200 and z == int(z), "require 8 to 200 whole teeth")
    z = int(z)
    m = scalar(p["module_mm"], 0.05, 100)
    angle = radians(scalar(p["pressure_deg"], 10, 35))
    r = m * z / 2
    base, tip, root = r * cos(angle), r + m, r - 1.25 * m
    rho = scalar(p["fillet_mm"], 0, m)
    thin = scalar(p["thin_mm"])
    check(thin >= 0, "negative pitch thinning")
    width = scalar(p["face_mm"], 0)
    bore = scalar(p["bore_mm"], 0, 2 * root)
    # Upper involute p(t) = base*(1+i*t)*exp(i*(C-t)), t = tan(local pressure angle).
    C = pi / (2 * z) - thin / (2 * r) + tan(angle) - angle
    t1 = sqrt((tip / base) ** 2 - 1)
    tip_angle = C - t1 + atan(t1)
    check(tip_angle > 0, "pointed or crossed tips")
    # Blend centre lies on the normal, one fillet radius outside the root circle.
    join = sqrt(root * (root + 2 * rho))
    if join <= base:
        t0 = 0.0
        tangent = join
        gap = C + atan2(rho, join)
    else:
        t0 = (sqrt((root + rho) ** 2 - base**2) - rho) / base
        tangent = base * hypot(1, t0)
        gap = C - t0 + atan2(base * t0 + rho, base)
    check(gap < pi / z and t0 < tan(angle), "overlapping root blends or missing pitch flank")
    return dict(
        teeth=z,
        pitch_mm=r,
        base_mm=base,
        root_mm=root,
        tip_mm=tip,
        face_mm=width,
        rim_mm=root - bore / 2,
        land_mm=2 * tip * tip_angle,
        blend_end_mm=tangent,
        base_angle_rad=C,
        root_angle_rad=gap,
        tip_angle_rad=tip_angle,
        start_roll=t0,
        end_roll=t1,
    )


def volume(p):
    """Green's theorem on one tooth pitch, including both signed fillet arcs."""
    g = describe(p)
    root, tip, base = g["root_mm"], g["tip_mm"], g["base_mm"]
    z, rho = g["teeth"], p["fillet_mm"]
    delta = g["root_angle_rad"] - g["base_angle_rad"] + g["start_roll"]
    blend = (root + rho) * rho * cos(delta) - rho**2 * (pi / 2 - delta)
    flank = base**2 * (g["end_roll"] ** 3 - g["start_roll"] ** 3) / 3
    sector = root**2 * (pi / z - g["root_angle_rad"]) + tip**2 * g["tip_angle_rad"]
    return scalar((z * (sector + blend + flank) - pi * (p["bore_mm"] / 2) ** 2) * p["face_mm"], 0)


def controls(g):
    """Convert Taylor coefficients into one Bernstein polynomial per flank."""
    t = g["start_roll"]
    dt = g["end_roll"] - t
    base = g["base_mm"]
    a = g["base_angle_rad"] - t
    # Taylor remainder plus endpoint correction, before floating point and CAD tolerances.
    n = 13
    error = 2 * base * hypot(n, t + dt) * dt ** (n + 1) / factorial(n + 1)
    check(error < 1e-7, "involute approximation outside tolerance")
    terms = [
        rect(base, a) * (1 - k + 1j * t) * (-1j * dt) ** k / factorial(k) for k in range(n + 1)
    ]
    points = [sum(terms[k] * comb(j, k) / comb(n, k) for k in range(j + 1)) for j in range(n + 1)]
    if t == 0:
        # Keep a defined tangent at the base cusp. Bernstein weights are nonnegative.
        points[1] = points[0] + rect(1e-6, a)
    points[-1] = rect(g["tip_mm"], g["tip_angle_rad"])
    return points


def solid(p):
    import cadquery as cq

    g = describe(p)
    root, tip, rho = g["root_mm"], g["tip_mm"], p["fillet_mm"]
    gap, C, z = g["root_angle_rad"], g["base_angle_rad"], g["teeth"]
    start = rect(root, gap)
    center = rect(root + rho, gap)
    curve = controls(g)
    tangent = curve[0] if g["start_roll"] else rect(g["blend_end_mm"], C)
    bisector = start + tangent - 2 * center
    middle = center + rho * bisector / abs(bisector)

    def v(point):
        return cq.Vector(point.real, point.imag, 0)

    def arc(a, b, c):
        return cq.Edge.makeThreePointArc(v(a), v(b), v(c))

    edges = [arc(start.conjugate(), middle.conjugate(), tangent.conjugate())]
    if tangent != curve[0]:
        edges.append(cq.Edge.makeLine(v(tangent.conjugate()), v(curve[0].conjugate())))
    edges.append(cq.Edge.makeBezier([v(x.conjugate()) for x in curve]))
    edges.append(arc(curve[-1].conjugate(), tip, curve[-1]))
    edges.append(cq.Edge.makeBezier([v(x) for x in reversed(curve)]))
    if tangent != curve[0]:
        edges.append(cq.Edge.makeLine(v(curve[0]), v(tangent)))
    edges.extend(
        [arc(tangent, middle, start), arc(start, rect(root, pi / z), rect(root, tau / z - gap))]
    )
    origin, axis = (0, 0, 0), (0, 0, 1)
    wire = cq.Wire.assembleEdges(
        [e.rotate(origin, axis, 360 * i / z) for i in range(z) for e in edges]
    )
    hole = cq.Wire.makeCircle(p["bore_mm"] / 2, origin, axis)
    part = cq.Solid.extrudeLinear(wire, [hole], (0, 0, p["face_mm"]))
    check(
        part.isValid()
        and len(part.Solids()) == 1
        and isclose(part.Volume(), volume(p), rel_tol=2e-7),
        "gear topology or tooth volume mismatch",
    )
    return part


def measure(solid, at):
    """Collect the lower end arcs on the axis, in assembly coordinates."""
    arcs = []
    for edge in solid.Edges():
        if edge.geomType() != "CIRCLE":
            continue
        origin = edge.arcCenter()
        if hypot(origin.x - at[0], origin.y - at[1]) > 1e-5 or abs(origin.z - at[2]) > 1e-5:
            continue
        arcs.append(
            dict(
                center_mm=list(origin.toTuple()),
                middle_mm=list(edge.positionAt(0.5).toTuple()),
                radius_mm=edge.radius(),
                length_mm=edge.Length(),
            )
        )
    return arcs


def verify_arcs(p, at, phase, arcs, seat=None):
    """One bore, one tip arc and one intervening root arc per pitch."""
    from math import dist

    g = describe(p)
    z = g["teeth"]
    expected = {("bore", 0)} if not seat else set()
    if seat:
        from math import asin

        bore = [a for a in arcs if abs(a["radius_mm"] - seat["R"]) < 1e-5]
        target = seat["R"] * (tau - 2 * seat["n"] * asin(seat["W"] / (2 * seat["R"])))
        check(
            all(dist(at, a["center_mm"]) < 1e-5 for a in bore)
            and abs(sum(scalar(a["length_mm"], 0) for a in bore) - target) < 1e-5,
            "machined gear bore mismatch",
        )
        arcs = [a for a in arcs if a not in bore]
    for i in range(z):
        expected.update({("tip", i), ("root", i)})
    check(isinstance(arcs, list) and len(arcs) == len(expected), "missing gear arcs")
    for arc in arcs:
        x, y, h = arc["middle_mm"]
        a = atan2(y - at[1], x - at[0]) - radians(phase)
        r = scalar(arc["radius_mm"], 0)
        if abs(r - p["bore_mm"] / 2) < 1e-5:
            key = ("bore", 0)
            length = pi * p["bore_mm"]
        else:
            tip = abs(r - g["tip_mm"]) < 1e-5
            radius = g["tip_mm"] if tip else g["root_mm"]
            half = g["tip_angle_rad"] if tip else pi / z - g["root_angle_rad"]
            length = 2 * radius * half
            index = (a * z / pi - (0 if tip else 1)) / 2
            key = ("tip" if tip else "root", round(index) % z)
            check(
                abs(index - round(index)) * tau * radius / z < 1e-5 and abs(radius - r) < 1e-5,
                "STEP tooth indexing or radius mismatch",
            )
        check(
            key in expected
            and dist(at, arc["center_mm"]) < 1e-5
            and abs(h - at[2]) < 1e-5
            and abs(scalar(arc["length_mm"]) - length) < 1e-5,
            "STEP tooth or bore arc mismatch",
        )
        expected.remove(key)
    check(not expected, "missing gear arcs")


def records(model, cad, verified=None):
    definitions = {}
    for d in model["definitions"]:
        if any(f["shape"] == "spur" for f in d["features"]):
            check(len(d["features"]) == 1, "spur gear must be the complete part")
            definitions[d["id"]] = d["features"][0]
    gears = {}
    for o in model["occurrences"]:
        if o["part"] not in definitions:
            continue
        key = o["id"]
        p = definitions[o["part"]]
        rx, ry, phase = o.get("rotate_deg", [0, 0, 0])
        check(
            rx == ry == 0 and abs(scalar(phase)) <= 360,
            "place gear along +Z with phase within one turn",
        )
        at = o.get("at_mm", [0, 0, 0])
        facts = cad["parts"][key]
        x, y, h = at
        seat = next((v for v in cad.get("couplings", {}).values() if v["hub"] == key), None)
        center = seat["hub_center"] if seat else [x, y, h + p["face_mm"] / 2]
        check(
            isclose(facts["volume_mm3"], seat["hub_volume"] if seat else volume(p), rel_tol=2e-7)
            and all(abs(a - b) < 1e-5 for a, b in zip(center, facts["center_mm"], strict=True))
            and abs(facts["bounds_mm"][0][2] - h) < 1e-5
            and abs(facts["bounds_mm"][1][2] - h - p["face_mm"]) < 1e-5,
            "gear volume or position mismatch",
        )
        observations = {}
        for src in ("assembly", "parts"):
            arcs = (
                measure(verified[src][key], at)
                if verified is not None
                else cad["gears"][key]["arcs"][src]
            )
            verify_arcs(p, at, phase, arcs, seat)
            observations[src] = arcs
        gears[key] = dict(profile=p, at_mm=at, phase_deg=phase, arcs=observations)
        if seat:
            gears[key]["bore_envelope_mm"] = seat["root"] - seat["rim_mm"]
    return gears


def bind(params, geometry):
    keys = params.pop("occurrences")
    check(
        isinstance(keys, list)
        and len(keys) == 2
        and keys[0] != keys[1]
        and geometry
        and all(name(k) in geometry.get("gears", {}) for k in keys),
        "bind two distinct generated spur gears, pinion first",
    )
    check(
        not {"pinion", "wheel", "center_mm", "axial_offset_mm", "phase_rad"}.intersection(params),
        "do not override mounted gear dimensions or placement",
    )
    a, b = [geometry["gears"][k] for k in keys]
    dx, dy, dz = [v - u for u, v in zip(a["at_mm"], b["at_mm"], strict=True)]
    bearing = atan2(dy, dx)
    # A tooth on one centreline faces a gap on the other. Periodic in either tooth pitch.
    phase = remainder(
        a["profile"]["teeth"] * (radians(a["phase_deg"]) - bearing)
        + b["profile"]["teeth"] * (radians(b["phase_deg"]) - bearing - pi)
        - pi,
        tau,
    )
    return dict(
        params,
        pinion=a["profile"],
        wheel=b["profile"],
        center_mm=hypot(dx, dy),
        axial_offset_mm=dz,
        phase_rad=phase,
    )


def roll(mate, gears, parts):
    """Measure the two constant sections on the same transverse plane over one pitch."""
    import cadquery as cq
    from caseio import count

    n = count(mate["stations"], 8, 128)
    check(gears and all(mate[s] in gears for s in ("a", "b")), "roll requires two spur gears")

    def section(key):
        record = gears[key]
        x, y, h = record["at_mm"]
        edges = [
            e
            for e in parts[key].Edges()
            if abs(e.BoundingBox().zmax - h) < 1e-5
            and abs(e.BoundingBox().zmin - h) < 1e-5
            and not e.IsClosed()
            and (
                "bore_envelope_mm" not in record
                or hypot(e.positionAt(0.5).x - x, e.positionAt(0.5).y - y)
                > record["bore_envelope_mm"] + 1e-5
            )
        ]
        z = record["profile"]["teeth"]
        check(len(edges) in (6 * z, 8 * z), "incomplete STEP tooth contour")
        ring = cq.Compound.makeCompound(edges).translate((0, 0, -h))
        return lambda i: ring.rotate((x, y, 0), (x, y, 1), 360 * i / (z * n))

    a, b = section(mate["a"]), section(mate["b"])
    return dict(id=mate["id"], gaps_mm=[a(i).distance(b(-i)) for i in range(n)])


def roll_assessment(m, measured, gears, result):
    from math import acos
    from caseio import count
    from dfx_common import nn
    from interfaces import limits

    fields(m, "id kind a b stations min_gap_mm min_overlap_mm")
    fields(measured, "id gaps_mm")
    n = count(m["stations"], 8, 128)
    gaps = measured["gaps_mm"]
    check(isinstance(gaps, list) and len(gaps) == n, "incomplete rolling observations")
    gaps = [nn(x) for x in gaps]
    bound = scalar(m["min_gap_mm"], 1e-5)
    pair = bind(dict(occurrences=[m["a"], m["b"]]), dict(gears=gears))
    a, b = pair["pinion"], pair["wheel"]
    check(all(a[k] == b[k] for k in ("pressure_deg", "module_mm")), "incompatible mesh")
    dz = pair["axial_offset_mm"]
    overlap = min(a["face_mm"], dz + b["face_mm"]) - max(dz, 0)
    # Independent normal-space identity using the operating tooth thicknesses.
    g = [describe(p) for p in (a, b)]
    bases = sum(p["base_mm"] for p in g)
    check(pair["center_mm"] > bases, "rolling comparison requires a common tangent")
    angle = acos(bases / pair["center_mm"])
    space = pi * a["module_mm"] * cos(radians(a["pressure_deg"])) / 2
    half = sum(p["base_mm"] * (p["base_angle_rad"] - tan(angle) + angle) for p in g)
    expected = space - half - abs(pair["phase_rad"]) * bases / (a["teeth"] + b["teeth"])
    error = max(abs(d - expected) for d in gaps)
    result.update(
        basis="sampled",
        stations=n,
        overlap_mm=overlap,
        min_gap_mm=min(gaps),
        max_gap_mm=max(gaps),
        expected_gap_mm=expected,
        max_difference_mm=error,
    )
    return limits(
        result,
        dict(
            normal_gap=min(gaps) - bound,
            profile_agreement=1e-5 - error,
            face_overlap=overlap - scalar(m["min_overlap_mm"], 0),
        ),
    )
